# agent/routing/light_router.py
"""
第2层：轻量级意图识别（1次 LLM 分类 + 1次 LLM 格式化）
支持 debug 模式返回步骤
"""

import json
import re
from datetime import datetime
from utils.llm_client import call_llm
from agent.tools.registry import TOOL_FUNCTIONS
from agent.core.executor import ToolExecutor
from utils.wiki_sync import read_wiki_page


class LightRouter:
    @staticmethod
    def route(question, context=None, history=None):
        """
        路由决策（含历史）
        """
        if context is None:
            context = {}
        if history is None:
            history = []
        
        # 构建包含历史的上下文描述
        history_summary = ""
        if history:
            recent = history[-4:]  # 最近4条
            history_summary = "\n对话历史（最近几轮）：\n"
            for msg in recent:
                role = "用户" if msg.get('role') == 'user' else "助手"
                content = msg.get('content', '')[:100]
                history_summary += f"- {role}: {content}...\n"
        
        prompt = f"""
你是一个意图识别助手。用户问了一个关于房屋管理的问题。

{history_summary}

用户问题：{question}

请判断这个问题需要什么来处理：

选项：
1. wiki_only - 只需要读知识库（租金标准、租约条款、押金规则等静态知识）
2. need_tool - 需要查询数据库（当月账单、最新用量、逾期状态等实时数据）
3. need_both - 两者都需要
4. complex - 复杂问题，需要多步推理（如分析、建议、报告生成）
5. unclear - 问题不清晰，需要用户补充信息

注意：
- 如果用户指定了房间名，在参数中提取
- 如果用户提到"这个月"，提取当前月份 {datetime.now().strftime('%Y-%m')}
- 如果用户提到"8月"，提取 2026-08
- 如果用户使用代词（它、这个房间），结合对话历史推断所指房间

返回格式（必须是有效的 JSON）：
{{"type": "wiki_only"}}
或
{{"type": "need_tool", "tool": "get_room_bills", "params": {{"room_name": "205", "month": "2026-08"}}}}
或
{{"type": "need_both", "tool": "get_room_bills", "params": {{"room_name": "205", "month": "2026-08"}}}}
或
{{"type": "complex"}}
或
{{"type": "unclear", "hint": "请告诉我需要查询哪个房间"}}

只返回 JSON，不要其他内容。
"""
        
        try:
            response = call_llm([
                {"role": "user", "content": prompt}
            ], temperature=0.1)
            return json.loads(response)
        except Exception as e:
            print(f"⚠️ 意图识别失败: {e}")
            return {"type": "unclear", "hint": "未能理解您的问题，请重新表述"}
    
    @staticmethod
    def execute(decision, question, context=None, history=None, debug=False):
        """执行工具（含步骤收集）"""
        if context is None:
            context = {}
        if history is None:
            history = []
        
        steps = []
        decision_type = decision.get('type')
        
        if decision_type == 'wiki_only':
            steps.append({"type": "wiki_only", "content": "📄 读取知识库..."})
            room_name = decision.get('params', {}).get('room_name') or context.get('room_name')
            if not room_name:
                room_name = LightRouter._extract_room_from_history(history)
            if room_name:
                content = LightRouter._read_wiki(room_name)
                if content:
                    steps.append({"type": "wiki_only", "content": f"✅ 找到 {room_name} 的 Wiki 页面"})
                    result = LightRouter._format_answer(question, content, None, history, debug)
                    if debug:
                        return {**result, "steps": steps}
                    return result
            steps.append({"type": "wiki_only", "content": "❌ 未找到相关知识"})
            result = LightRouter._format_answer(question, None, {"error": "未找到相关知识"}, history, debug)
            if debug:
                return {**result, "steps": steps}
            return result
        
        elif decision_type in ['need_tool', 'need_both']:
            tool_name = decision.get('tool')
            params = decision.get('params', {})
            steps.append({"type": "tool_call", "content": f"🔧 调用工具: {tool_name}"})
            
            # 补全参数
            if not params.get('room_name') and context.get('room_name'):
                params['room_name'] = context['room_name']
            if not params.get('room_name'):
                room_from_history = LightRouter._extract_room_from_history(history)
                if room_from_history:
                    params['room_name'] = room_from_history
            if not params.get('month'):
                params['month'] = datetime.now().strftime('%Y-%m')
            
            steps.append({"type": "tool_params", "content": f"📋 参数: {json.dumps(params, ensure_ascii=False)}"})
            
            tool_result = None
            if tool_name and tool_name in TOOL_FUNCTIONS:
                try:
                    tool_result = ToolExecutor.execute(tool_name, **params)
                    steps.append({"type": "tool_result", "content": "✅ 工具执行成功"})
                except Exception as e:
                    tool_result = {"error": str(e)}
                    steps.append({"type": "tool_error", "content": f"❌ 工具执行失败: {e}"})
            else:
                steps.append({"type": "tool_error", "content": f"❌ 未知工具: {tool_name}"})
            
            wiki_content = None
            if decision_type == 'need_both' and params.get('room_name'):
                steps.append({"type": "wiki_read", "content": f"📄 读取 {params['room_name']} 的 Wiki..."})
                wiki_content = LightRouter._read_wiki(params['room_name'])
                if wiki_content:
                    steps.append({"type": "wiki_read", "content": "✅ Wiki 读取成功"})
            
            result = LightRouter._format_answer(question, wiki_content, tool_result, history, debug)
            if debug:
                return {**result, "steps": steps}
            return result
        
        elif decision_type == 'complex':
            steps.append({"type": "complex", "content": "🧠 复杂问题，转交第3层"})
            result = {"status": "defer", "reason": "complex"}
            if debug:
                return {**result, "steps": steps}
            return result
        
        else:
            steps.append({"type": "unclear", "content": "⚠️ 问题不清晰"})
            result = {"status": "unclear", "hint": decision.get('hint', '请提供更多信息')}
            if debug:
                return {**result, "steps": steps}
            return result
    
    @staticmethod
    def _read_wiki(room_name):
        """读取 Wiki 页面"""
        paths = [
            f"房屋结构/房间-{room_name}.md",
            f"租约/租约-{room_name}",
        ]
        for path in paths:
            content = read_wiki_page(path)
            if content:
                return content
        return None
    
    @staticmethod
    def _extract_room_from_history(history):
        """从对话历史中提取房间名"""
        if not history:
            return None
        import re
        for msg in reversed(history):
            if msg.get('role') == 'assistant':
                content = msg.get('content', '')
                match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', content)
                if match:
                    return match.group(1)
        return None
    
    @staticmethod
    def _format_answer(question, wiki_content, tool_result, history=None, debug=False):
        """格式化回答（含步骤收集）"""
        parts = []
        parts.append("你是一个房屋管理助手，需要根据以下信息回答用户问题。")
        parts.append("")
        
        if history:
            recent = history[-2:] if len(history) >= 2 else history
            history_text = "\n".join([f"{'用户' if m['role']=='user' else '助手'}: {m['content'][:200]}" for m in recent])
            parts.append("对话历史摘要：")
            parts.append(history_text)
            parts.append("")
        
        parts.append(f"用户问题：{question}")
        parts.append("")
        
        if wiki_content:
            parts.append("## 知识库内容")
            parts.append(wiki_content[:1500])
            parts.append("")
        
        if tool_result:
            parts.append("## 实时数据")
            parts.append(json.dumps(tool_result, ensure_ascii=False, indent=2))
            parts.append("")
        
        parts.append("请用友好、专业的房东视角回答。如果信息不足，告诉用户需要补充什么。")
        
        prompt = "\n".join(parts)
        
        try:
            answer = call_llm([
                {"role": "user", "content": prompt}
            ], temperature=0.3)
            return {"status": "ok", "answer": answer}
        except Exception as e:
            return {"status": "ok", "answer": f"抱歉，生成回答失败：{str(e)}"}