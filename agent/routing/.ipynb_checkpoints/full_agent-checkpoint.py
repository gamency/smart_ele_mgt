# agent/routing/full_agent.py
"""
第3层：完整 ReAct Agent（仅复杂问题触发）
"""

import re
import json
import time
from datetime import datetime, timedelta
from utils.llm_client import call_llm_with_retry, rate_limit_wait
from agent.tools.registry import TOOL_FUNCTIONS, TOOLS
from agent.core.executor import ToolExecutor
from agent.routing.light_router import LightRouter
from agent.prompt_manager import PromptManager
from flask import current_app
from models import db, Room, TenancyRecord

# ===== Prompt Manager 单例 =====
_prompt_manager = None

def get_prompt_manager():
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager


class FullAgent:
    @staticmethod
    def run(question, context=None, history=None, debug=True, max_iterations=5):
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
        
        # ===== 初始化所有变量（必须放在最前面） =====
        memory = []              # 给 LLM 的摘要（短）
        display_steps = []       # 给前端的完整展示（不截断）
        
        # ============================================================
        # 1. 动态生成工具描述（从注册表读取，不再依赖外部文件）
        # ============================================================
        tools_desc = []
        for tool in TOOLS:
            name = tool.get('name')
            desc = tool.get('description', '')
            params = tool.get('parameters', [])
            param_str = ', '.join(params) if params else ''
            tools_desc.append(f"- `{name}({param_str})`: {desc}")
        tools_content = "\n".join(tools_desc)
        
        # ============================================================
        # 3. 使用 PromptManager 渲染其他部分（rules / stop_conditions）
        # ============================================================
        pm = get_prompt_manager()
        rules_section = pm.get_section('rules')
        rules_content = rules_section['content'] if rules_section else ""
        # 获取各个 Section（包括动态的 facts）
        tools_section = pm.get_section('tools_full')
        tools_content_static = tools_section['content'] if tools_section else ""
        # 获取动态 facts
        facts_section = pm.get_section('facts')
        facts_content = facts_section['content'] if facts_section else ""
        stop_section = pm.get_section('stop_conditions')
        stop_content = stop_section['content'] if stop_section else ""
        
        # 渲染 Full Agent 模板，传入动态生成的 tools_content
        system_prompt = pm.render_template(
            'full_agent', 
            {'current_date': current_date_str,
             'current_month': current_month_str,
             'last_month': last_month_str,
             'tools_section': tools_content,
             'facts_section': facts_content,   # 动态生成的事实表
             'rules_section': rules_content,
             'stop_conditions': stop_content}
        )
        
        # 如果渲染失败，降级使用硬编码（但仍然包含动态内容）
        if not system_prompt:
            system_prompt = f"""
你是一个房屋管理助手智能体。你需要通过推理和使用工具来回答用户的问题。

【重要：当前时间】
- 当前日期：{current_date_str}
- 当前月份：{current_month_str}
- 查询"最近"、"这个月"的数据时，使用 {current_month_str}
- 查询"上月"、"上个月"的数据时，使用 {last_month_str}

可用工具：
{tools_content}

【重要规则】
{rules_content if rules_content else '- 一次只调用一个工具 chr(10)- 获取到足够数据后，立即输出 Answer + chr(10) +- 不要为了"更完整"而继续调用工具chr(10)- 所有月份参数格式为 YYYY-MM'}

【停止条件】
{stop_content if stop_content else '- 当你已经获取了足够回答用户问题的数据，直接输出 Answer chr(10)- 如果数据已经能够支持分析结论，不要继续调用工具'}

输出格式：
Thought: [分析当前情况]
Action: [工具名]
Action Input: [工具参数]

或者：
Thought: [分析结论]
Answer: [最终回答]
"""
        else:
            # 如果模板渲染成功，将事实表追加到 system_prompt 中（如果尚未包含）
            if facts_content and "房屋全局信息" not in system_prompt:
                # 尝试替换 {{facts}} 占位符（如果有）
                if '{{facts}}' in system_prompt:
                    system_prompt = system_prompt.replace('{{facts}}', facts_content)
                else:
                    system_prompt += "\n\n" + facts_content
        
        if debug:
            display_steps.append({
                "layer": 7,
                "name": "Full Agent 启动",
                "icon": "🤖",
                "input": f"问题: {question}",
                "output": f"当前时间: {current_date_str}\n工具数量: {len(TOOLS)}\n事实表已加载: {bool(facts_content)}",
                "status": "success"
            })
        
        for i in range(max_iterations):
            # Agent 步骤间隔
            if i > 0:
                wait_time = 3 + (i * 1)
                print(f"⏳ Agent 步骤间隔 {wait_time} 秒...")
                time.sleep(wait_time)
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
                response = call_llm_with_retry([
                    {"role": "user", "content": prompt}
                ], temperature=0.2)
            except Exception as e:
                error_msg = f"Agent 思考失败：{str(e)}"
                
                if memory:
                    partial_answer = f"⚠️ 分析过程中断，但已获取部分数据：\n\n" + "\n".join(memory[:3])
                    if debug:
                        display_steps.append({
                            "layer": 7,
                            "name": "Full Agent 部分完成",
                            "icon": "⚠️",
                            "input": f"第 {i+1} 步",
                            "output": partial_answer[:] + ("..." if len(partial_answer) > 500 else ""),
                            "status": "error"
                        })
                        display_steps = FullAgent._normalize_steps(display_steps)
                        return partial_answer, display_steps
                    return partial_answer
                
                if debug:
                    display_steps.append({
                        "layer": 7,
                        "name": "Full Agent 错误",
                        "icon": "❌",
                        "input": f"第 {i+1} 步思考",
                        "output": error_msg,
                        "status": "error"
                    })
                    display_steps = FullAgent._normalize_steps(display_steps)
                    return f"❌ {error_msg}", display_steps
                return f"❌ {error_msg}"
            
            # ===== 检查是否有 Thought 和 Action =====
            has_thought = 'Thought:' in response
            has_action = 'Action:' in response and 'Action Input:' in response
            has_answer = 'Answer:' in response
            
            # ===== 提取 Thought 内容 =====
            thought_content = None
            if has_thought:
                try:
                    thought_parts = response.split('Thought:', 1)[1]
                    if has_action:
                        thought_content = thought_parts.split('Action:', 1)[0].strip()
                    elif has_answer:
                        thought_content = thought_parts.split('Answer:', 1)[0].strip()
                    else:
                        thought_content = thought_parts.strip()
                except:
                    thought_content = response[:200]
            
            # ===== 提取 Action 内容 =====
            action_content = None
            action_input_content = None
            action_match = None
            input_match = None
            
            if has_action:
                try:
                    action_match = re.search(r'Action:\s*(.+)', response)
                    if action_match:
                        action_content = action_match.group(1).strip()
                except:
                    pass
                try:
                    input_match = re.search(r'Action Input:\s*(.+)', response)
                    if input_match:
                        action_input_content = input_match.group(1).strip()
                except:
                    pass
            
            # ===== 如果有 Answer，直接返回 =====
            if has_answer:
                answer = response.split('Answer:')[-1].strip()
                if debug:
                    step_output = ""
                    if thought_content:
                        step_output += f"💭 Thought:\n{thought_content}\n\n"
                    if action_content:
                        step_output += f"🔧 Action: {action_content}\n"
                    if action_input_content:
                        step_output += f"📥 Action Input: {action_input_content}\n\n"
                    step_output += f"✅ Answer:\n{answer}"
                    
                    display_steps.append({
                        "layer": 7,
                        "name": "Full Agent 完成",
                        "icon": "✅",
                        "input": f"第 {i+1} 步",
                        "output": step_output,
                        "status": "success"
                    })
                
                # ===== 在返回前，判断是否值得写入 Wiki =====
                if debug and answer:
                    try:
                        wiki_decision = FullAgent._judge_wiki_worth(
                            question, answer, context, memory, debug
                        )

                        decision_output = (
                            f"决策: {'✅ 写入知识库' if wiki_decision.get('should_write') else '⏭️ 跳过写入'}\n"
                            f"理由: {wiki_decision.get('reason', '无')}\n"
                            f"置信度: {wiki_decision.get('confidence', 0)}"
                        )
                        display_steps.append({
                            "layer": 7,
                            "name": "Wiki 写入评估",
                            "icon": "📋",
                            "input": "评估该问答是否值得写入知识库",
                            "output": decision_output,
                            "status": "success"
                        })
                        if wiki_decision.get('should_write') and wiki_decision.get('confidence', 0) > 0.6:
                            wiki_path = FullAgent._write_to_wiki(question, answer, context, wiki_decision)
                            if wiki_path:
                                display_steps.append({
                                    "layer": 7,
                                    "name": "Wiki 自动更新",
                                    "icon": "📝",
                                    "input": f"分类: {wiki_decision.get('category')}",
                                    "output": f"✅ 已写入 Wiki: {wiki_decision.get('title')}\n路径: {wiki_path}",
                                    "status": "success"
                                })
                    except Exception as e:
                        print(f"⚠️ Wiki 写入失败: {e}")
                        display_steps.append({
                            "layer": 7,
                            "name": "Wiki 评估异常",
                            "icon": "⚠️",
                            "input": None,
                            "output": f"评估过程出错: {str(e)}",
                            "status": "error"
                        })
                
                display_steps = FullAgent._normalize_steps(display_steps)
                return answer, display_steps
            
            # ===== 执行工具 =====
            if has_action and action_match and input_match:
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
                
                # ===== 给 LLM 的 Memory：摘要 =====
                summary = FullAgent._summarize_tool_result(tool_name, result)
                memory.append(f"调用 {tool_name}({params}) 返回: {summary}")
                
                # ===== 给前端的展示：完整 ReAct 步骤 =====
                if debug:
                    step_output = ""
                    if thought_content:
                        step_output += f"💭 Thought:\n{thought_content}\n\n"
                    step_output += f"🔧 Action: {tool_name}\n"
                    step_output += f"📥 Action Input: {tool_input}\n\n"
                    step_output += f"📤 Observation:\n{FullAgent._format_full_output(result)}"
                    
                    display_steps.append({
                        "layer": 7,
                        "name": f"Full Agent 步骤 {i+1}",
                        "icon": "🔄",
                        "input": None,
                        "output": step_output,
                        "status": "success"
                    })
                continue
            
            # ===== 没有 Action 也没有 Answer =====
            memory.append(f"思考: {response[:100]}...")
        
        # ===== 超时处理 =====
        error_msg = "抱歉，处理超时，请尝试简化您的问题。"
        if memory:
            partial_answer = f"⚠️ 处理超时，但已获取部分数据：\n\n" + "\n".join(memory[:3])
            if debug:
                display_steps.append({
                    "layer": 7,
                    "name": "Full Agent 部分完成",
                    "icon": "⚠️",
                    "input": None,
                    "output": partial_answer[:] + ("..." if len(partial_answer) > 500 else ""),
                    "status": "error"
                })
                display_steps = FullAgent._normalize_steps(display_steps)
                return partial_answer, display_steps
            return partial_answer
        
        if debug:
            display_steps.append({
                "layer": 7,
                "name": "Full Agent 超时",
                "icon": "⏰",
                "input": None,
                "output": error_msg,
                "status": "error"
            })
            display_steps = FullAgent._normalize_steps(display_steps)
            return error_msg, display_steps
        return error_msg
    
    # ================================================================
    # 步骤规范化
    # ================================================================
    
    @staticmethod
    def _normalize_steps(steps):
        """过滤并规范化所有步骤，确保前端不显示 undefined"""
        valid_steps = []
        for s in steps:
            if s is None or not isinstance(s, dict):
                continue
            if 'layer' not in s:
                s['layer'] = 7
            if 'name' not in s:
                s['name'] = '未知步骤'
            if 'icon' not in s:
                s['icon'] = '📌'
            if 'input' not in s:
                s['input'] = ''
            if 'output' not in s:
                s['output'] = ''
            if 'status' not in s:
                s['status'] = 'success'
            if 'children' in s and isinstance(s['children'], list):
                s['children'] = [c for c in s['children'] if c and isinstance(c, dict)]
            valid_steps.append(s)
        return valid_steps
    
    # ================================================================
    # 摘要和格式化
    # ================================================================
    
    @staticmethod
    def _summarize_tool_result(tool_name, result):
        """智能摘要（给 LLM 的 Memory，短）"""
        if result is None:
            return "无数据"
        
        if isinstance(result, str):
            return result[:300] + ("..." if len(result) > 300 else "")
        
        if isinstance(result, dict):
            if tool_name in ['query_public', 'get_public_usage']:
                total = result.get('total_usage', 0)
                cost = result.get('total_cost', 0)
                rooms = result.get('rooms', [])
                active = [r for r in rooms if r.get('usage', 0) > 5]
                if active:
                    room_str = ", ".join([f"{r.get('room')}:{r.get('usage',0)}度" for r in active[:3]])
                    return f"总用量{total}度，费用{cost}元，主要: {room_str}"
                return f"总用量{total}度，费用{cost}元"
            
            elif tool_name in ['query_bills', 'get_room_bills']:
                s = result.get('summary', {})
                return f"应收{s.get('total_amount',0)}元，已收{s.get('total_paid',0)}元，余额{s.get('total_balance',0)}元"
            
            elif tool_name in ['query_overview', 'get_overview_stats']:
                return f"应收{result.get('total_receivable',0)}元，实收{result.get('total_paid',0)}元，逾期{result.get('overdue_count',0)}笔"
            
            elif tool_name in ['query_overdue', 'get_overdue_rooms']:
                rooms = result.get('rooms', {})
                if rooms:
                    return f"{len(rooms)}个房间逾期，欠费{result.get('total_overdue_amount',0)}元"
                return "无逾期"
            
            return str(result)[:300] + ("..." if len(str(result)) > 300 else "")
        
        if isinstance(result, list):
            return f"[{len(result)}项] " + str(result[:2])
        
        return str(result)[:300] + ("..." if len(str(result)) > 300 else "")
    
    @staticmethod
    def _format_full_output(result):
        """完整格式化（给前端展示，不截断）"""
        if result is None:
            return "无数据"
        
        if isinstance(result, dict):
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        if isinstance(result, list):
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        return str(result)
    
    # ================================================================
    # Wiki 判断和写入
    # ================================================================
    
    @staticmethod
    def _judge_wiki_worth(question, answer, context, memory, debug=True):
        """
        LLM 判断：这个问答是否值得写入 Wiki
        """
        from agent.prompt_manager import PromptManager
        
        pm = PromptManager()
        memory_summary = "\n".join(memory[-3:]) if memory else "无"
        
        prompt = pm.render_template('wiki_judge', {
            'question': question,
            'answer': answer,
            'memory_summary': memory_summary
        })
        
        if not prompt:
            # 降级：简单规则判断
            return {
                "should_write": False,
                "reason": "模板渲染失败，跳过写入",
                "confidence": 0
            }
        
        try:
            response = call_llm_with_retry([
                {"role": "user", "content": prompt}
            ], temperature=0.2)
            return json.loads(response)
        except Exception as e:
            print(f"⚠️ Wiki 判断失败: {e}")
            return {
                "should_write": False,
                "reason": str(e),
                "confidence": 0
            }
    
    @staticmethod
    def _write_to_wiki(question, answer, context, decision):
        """
        将内容写入 Wiki
        """
        from utils.wiki_sync import write_wiki_page, ensure_wiki_dir
        from agent.wiki_retriever import get_retriever
        from datetime import datetime
        
        category = decision.get('category', '房屋结构')
        title = decision.get('title', '未命名')
        content = decision.get('content', '')
        
        if not content:
            # 如果没有提供内容，用问答生成
            content = f"""# {title}
            
            ## 问题
            {question}
            
            ## 答案
            {answer}
            
            ---
            *由系统自动生成，最后更新于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
            """
        
        # 确保目录存在
        ensure_wiki_dir()
        
        # 确保分类目录存在
        import os
        category_dir = os.path.join('wiki', category)
        os.makedirs(category_dir, exist_ok=True)
        
        # 写入文件
        path = f"{category}/{title}.md"
        write_wiki_page(path, content)
        
        print(f"📝 Wiki 已写入: {path}")
        return path
    
    # ================================================================
    # 工具调用（新增 get_all_room_rents 传参）
    # ================================================================
    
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
            return ToolExecutor.execute('get_room_bills', room_name=room, month=month)
        
        elif tool_name in ['query_usage', 'get_room_usage']:
            room = params.get('room_name', params.get('room', ''))
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            return ToolExecutor.execute('get_room_usage', room_name=room, month=month)
        
        elif tool_name in ['query_overdue', 'get_overdue_rooms']:
            return ToolExecutor.execute('get_overdue_rooms')
        
        elif tool_name in ['query_overview', 'get_overview_stats']:
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            return ToolExecutor.execute('get_overview_stats', month=month)
        
        elif tool_name in ['query_public', 'get_public_usage']:
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            return ToolExecutor.execute('get_public_usage', month=month)
        
        elif tool_name in ['search_repair', 'get_repair_records']:
            device = params.get('device', params.get('device_type', ''))
            return ToolExecutor.execute('get_repair_records', device_type=device)
        
        elif tool_name == 'get_all_room_rents':
            # 正确传递 exclude_rooms 参数
            exclude = params.get('exclude_rooms')
            return TOOL_FUNCTIONS['get_all_room_rents'](exclude_rooms=exclude)
        
        else:
            return f"未知工具：{tool_name}"