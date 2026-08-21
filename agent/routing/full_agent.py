# agent/routing/full_agent.py
"""
第3层：完整 ReAct Agent（仅复杂问题触发）
"""

import re
import json
from datetime import datetime, timedelta
from utils.llm_client import call_llm
from agent.tools.registry import TOOL_FUNCTIONS
from agent.core.executor import ToolExecutor
from agent.routing.light_router import LightRouter


class FullAgent:
    @staticmethod
    def run(question, context=None, history=None, debug=False, max_iterations=6):
        """运行完整 Agent（支持 debug 模式）"""
        if context is None:
            context = {}
        if history is None:
            history = []
        
        # ===== 计算当前日期 =====
        today = datetime.now()
        current_year = today.year
        current_month = today.month
        current_date_str = today.strftime('%Y年%m月%d日')
        current_month_str = today.strftime('%Y-%m')
        last_month = (today.replace(day=1) - timedelta(days=1))
        last_month_str = last_month.strftime('%Y-%m')
        
        memory = []
        steps = []
        
        # ===== System Prompt（含当前日期） =====
        system_prompt = f"""
你是一个房屋管理助手智能体。你需要通过推理和使用工具来回答用户的问题。

【重要：当前时间】
- 当前日期：{current_date_str}
- 当前年份：{current_year}年
- 当前月份：{current_month}月
- 查询"最近"、"这个月"的数据时，使用月份 {current_month_str}
- 查询"上月"、"上个月"的数据时，使用月份 {last_month_str}

可用工具：
1. read_wiki(room_name) - 读取房间的知识库页面
2. query_bills(room_name, month) - 查询房间账单
3. query_usage(room_name, month) - 查询水电用量
4. query_overdue() - 查询逾期房间
5. query_overview(month) - 查询整体统计
6. query_public(month) - 查询公共用电
7. search_repair(device) - 查询维修记录

【重要规则】
- 你已经调用过的工具不要重复调用（除非有新参数）
- 如果已经获取了足够的数据，直接给出 Answer
- 一次只调用一个工具
- 观察结果后决定下一步
- 所有月份参数格式为 YYYY-MM，例如 2026-08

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
                "output": f"开始多步推理，当前时间: {current_date_str}",
                "status": "processing"
            })
        
        for i in range(max_iterations):
            # 构建包含历史结果的 prompt
            parts = []
            parts.append(system_prompt)
            parts.append("")
            if context:
                parts.append(f"当前上下文：房间={context.get('room_name')}, 月份={context.get('month')}")
            parts.append("")
            if memory:
                parts.append("已执行的步骤和结果：")
                for mem in memory[-5:]:
                    parts.append(f"  - {mem}")
            parts.append("")
            parts.append(f"用户问题：{question}")
            parts.append("")
            parts.append("请思考并决定下一步：")
            
            prompt = "\n".join(parts)
            
            if debug:
                steps.append({
                    "layer": 7,
                    "name": f"Full Agent 思考 {i+1}",
                    "icon": "💭",
                    "input": prompt[:300] + ("..." if len(prompt) > 300 else ""),
                    "output": None,
                    "status": "processing"
                })
            
            try:
                response = call_llm([
                    {"role": "user", "content": prompt}
                ], temperature=0.2)
            except Exception as e:
                error_msg = f"Agent 思考失败：{str(e)}"
                if debug:
                    steps[-1]["output"] = f"❌ {error_msg}"
                    steps[-1]["status"] = "error"
                    return f"❌ {error_msg}", steps
                return f"❌ {error_msg}"
            
            if debug and steps:
                steps[-1]["output"] = response[:400] + ("..." if len(response) > 400 else "")
                steps[-1]["status"] = "success"
            
            # 检查是否回答
            if 'Answer:' in response:
                answer = response.split('Answer:')[-1].strip()
                if debug:
                    steps.append({
                        "layer": 7,
                        "name": "Full Agent 完成",
                        "icon": "✅",
                        "input": None,
                        "output": f"回答: {answer[:200]}{'...' if len(answer) > 200 else ''}",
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
                            "output": str(result)[:400] + ("..." if len(str(result)) > 400 else ""),
                            "status": "success"
                        })
                    continue
            
            # 没有 Action 也没有 Answer
            memory.append(f"思考: {response[:100]}...")
        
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