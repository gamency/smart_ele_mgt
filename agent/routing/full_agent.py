# agent/routing/full_agent.py
"""
第3层：完整 ReAct Agent（仅复杂问题触发）
"""

import re
import json
import time
from datetime import datetime, timedelta
from utils.llm_client import call_llm_with_retry, rate_limit_wait
from agent.tools.registry import TOOL_FUNCTIONS
from agent.core.executor import ToolExecutor
from agent.routing.light_router import LightRouter


class FullAgent:
    @staticmethod
    def run(question, context=None, history=None, debug=False, max_iterations=5):
        """运行完整 Agent（支持 debug 模式）"""
        if context is None:
            context = {}
        if history is None:
            history = []
        
        today = datetime.now()
        current_date_str = today.strftime('%Y年%m月%d日')
        current_month_str = today.strftime('%Y-%m')
        last_month = (today.replace(day=1) - timedelta(days=1))
        last_month_str = last_month.strftime('%Y-%m')
        
        memory = []
        steps = []
        
        system_prompt = f"""
你是一个房屋管理助手智能体。你需要通过推理和使用工具来回答用户的问题。

【重要：当前时间】
- 当前日期：{current_date_str}
- 当前月份：{current_month_str}
- 查询"最近"、"这个月"的数据时，使用 {current_month_str}
- 查询"上月"、"上个月"的数据时，使用 {last_month_str}

可用工具：
1. query_public(month) - 查询公共用电数据
2. query_bills(room_name, month) - 查询房间账单
3. query_overview(month) - 查询整体统计
4. query_overdue() - 查询逾期房间
5. read_wiki(room_name) - 读取知识库

【重要规则】
- 一次只调用一个工具
- 获取到足够数据后，立即输出 Answer
- 不要为了"更完整"而继续调用工具
- 所有月份参数格式为 YYYY-MM

【停止条件】
- 当你已经获取了足够回答用户问题的数据，直接输出 Answer
- 如果数据已经能够支持分析结论，不要继续调用工具

输出格式：
Thought: [分析当前情况]
Action: [工具名]
Action Input: [工具参数]

或者：
Thought: [分析结论]
Answer: [最终回答]
"""
        
        if debug:
            steps.append({
                "layer": 7,
                "name": "Full Agent 启动",
                "icon": "🤖",
                "input": f"问题: {question}",
                "output": f"当前时间: {current_date_str}",
                "status": "processing"
            })
        
        for i in range(max_iterations):
            # ===== Agent 步骤间隔（避免限流） =====
            if i > 0:
                wait_time = 3 + (i * 10)  # 3s, 4s, 5s, ...
                print(f"⏳ Agent 步骤间隔 {wait_time} 秒...")
                time.sleep(wait_time)
                # 额外调用限流等待
                rate_limit_wait()
            
            # 构建 prompt
            parts = []
            parts.append(system_prompt)
            parts.append("")
            if memory:
                parts.append("已执行的步骤和结果：")
                for mem in memory:
                    parts.append(f"  - {mem}")
            parts.append("")
            parts.append(f"用户问题：{question}")
            parts.append("")
            parts.append("请思考并决定下一步：")
            
            prompt = "\n".join(parts)
            
            try:
                # ===== 使用带重试的 LLM 调用 =====
                response = call_llm_with_retry([
                    {"role": "user", "content": prompt}
                ], temperature=0.2)
            except Exception as e:
                error_msg = f"Agent 思考失败：{str(e)}"
                if debug:
                    steps.append({
                        "layer": 7,
                        "name": "Full Agent 错误",
                        "icon": "❌",
                        "input": None,
                        "output": error_msg,
                        "status": "error"
                    })
                    steps = [s for s in steps if s is not None]
                    return error_msg, steps
                return error_msg
            
            # 检查是否有 Answer
            if 'Answer:' in response:
                answer = response.split('Answer:')[-1].strip()
                if debug:
                    steps.append({
                        "layer": 7,
                        "name": "Full Agent 完成",
                        "icon": "✅",
                        "input": None,
                        "output": answer[:300] + ("..." if len(answer) > 300 else ""),
                        "status": "success"
                    })
                    steps = [s for s in steps if s is not None]
                    return answer, steps
                return answer
            
            # 执行工具
            if 'Action:' in response and 'Action Input:' in response:
                action_match = re.search(r'Action:\s*(.+)', response)
                input_match = re.search(r'Action Input:\s*(.+)', response)
                
                if action_match and input_match:
                    tool_name = action_match.group(1).strip()
                    tool_input = input_match.group(1).strip()
                    
                    # 解析参数
                    try:
                        import ast
                        params = ast.literal_eval(tool_input)
                        if not isinstance(params, dict):
                            params = {}
                    except:
                        params = {}
                        if '=' in tool_input:
                            parts = tool_input.split(',')
                            for p in parts:
                                if '=' in p:
                                    key, val = p.split('=', 1)
                                    params[key.strip()] = val.strip().strip('"\'')
                    
                    # 调用工具
                    result = FullAgent._call_tool(tool_name, params)
                    memory.append(f"调用 {tool_name}({params}) 返回: {str(result)[:200]}...")
                    
                    if debug:
                        steps.append({
                            "layer": 7,
                            "name": f"Full Agent 工具调用",
                            "icon": "🔧",
                            "input": f"工具: {tool_name}, 参数: {params}",
                            "output": str(result)[:300] + ("..." if len(str(result)) > 300 else ""),
                            "status": "success"
                        })
                    continue
            
            # 没有 Action 也没有 Answer
            memory.append(f"思考: {response[:100]}...")
        
        # 超时
        error_msg = "抱歉，处理超时，请尝试简化您的问题。"
        if debug:
            steps.append({
                "layer": 7,
                "name": "Full Agent 超时",
                "icon": "⏰",
                "input": None,
                "output": error_msg,
                "status": "error"
            })
            steps = [s for s in steps if s is not None]
            return error_msg, steps
        return error_msg
    
    @staticmethod
    def _call_tool(tool_name, params):
        """调用工具"""
        if tool_name == 'read_wiki':
            room = params.get('room_name', params.get('room', ''))
            content = LightRouter._read_wiki(room)
            return content[:500] if content else f"未找到 {room} 的 Wiki 页面"
        
        elif tool_name in ['query_bills', 'get_room_bills']:
            room = params.get('room_name', params.get('room', ''))
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_room_bills', room_name=room, month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_usage', 'get_room_usage']:
            room = params.get('room_name', params.get('room', ''))
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_room_usage', room_name=room, month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_overdue', 'get_overdue_rooms']:
            result = ToolExecutor.execute('get_overdue_rooms')
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_overview', 'get_overview_stats']:
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_overview_stats', month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_public', 'get_public_usage']:
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_public_usage', month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['search_repair', 'get_repair_records']:
            device = params.get('device', params.get('device_type', ''))
            result = ToolExecutor.execute('get_repair_records', device_type=device)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        else:
            return f"未知工具：{tool_name}"