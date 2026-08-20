# agent/routing/light_router.py
"""
第2层：轻量级意图识别（1次 LLM 分类 + 1次 LLM 格式化）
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
    def route(question, context=None):
        """路由决策"""
        prompt = f"""
你是一个意图识别助手。用户问了一个关于房屋管理的问题。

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
    def execute(decision, question, context=None):
        """执行工具"""
        if context is None:
            context = {}
        
        decision_type = decision.get('type')
        
        if decision_type == 'wiki_only':
            room_name = decision.get('params', {}).get('room_name') or context.get('room_name')
            if room_name:
                content = LightRouter._read_wiki(room_name)
                if content:
                    return LightRouter._format_answer(question, content, None)
            return LightRouter._format_answer(question, None, {"error": "未找到相关知识"})
        
        elif decision_type in ['need_tool', 'need_both']:
            tool_name = decision.get('tool')
            params = decision.get('params', {})
            
            if not params.get('room_name') and context.get('room_name'):
                params['room_name'] = context['room_name']
            if not params.get('month'):
                params['month'] = datetime.now().strftime('%Y-%m')
            
            tool_result = None
            if tool_name and tool_name in TOOL_FUNCTIONS:
                try:
                    tool_result = ToolExecutor.execute(tool_name, **params)
                except Exception as e:
                    tool_result = {"error": str(e)}
            
            wiki_content = None
            if decision_type == 'need_both' and params.get('room_name'):
                wiki_content = LightRouter._read_wiki(params['room_name'])
            
            return LightRouter._format_answer(question, wiki_content, tool_result)
        
        elif decision_type == 'complex':
            return {"status": "defer", "reason": "complex"}
        
        else:
            return {"status": "unclear", "hint": decision.get('hint', '请提供更多信息')}
    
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
    def _format_answer(question, wiki_content, tool_result):
        """格式化回答"""
        parts = []
        parts.append("你是一个房屋管理助手，需要根据以下信息回答用户问题。")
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