# agent/routing/router.py
"""
分层路由主入口
"""

from agent.cache.cache import AgentCache
from agent.routing.quick_matcher import QuickMatcher
from agent.routing.light_router import LightRouter
from agent.routing.full_agent import FullAgent

cache = AgentCache()


def route_question(question, context=None, history=None):
    """
    分层路由主入口
    :param question: 当前用户问题
    :param context: 当前上下文（房间、月份等）
    :param history: 对话历史列表 [{"role": "user", "content": "..."}, ...]
    """
    if context is None:
        context = {}
    
    if history is None:
        history = []
    
    # 从历史中提取上下文（房间名、月份等）
    context = _extract_context_from_history(history, context)
    
    # 1. 检查缓存（使用 context + question）
    cached = cache.get(question, context)
    if cached:
        print("💾 命中缓存")
        return cached
    
    # 2. 第1层：快速关键词匹配
    quick_result = QuickMatcher.match(question)
    if quick_result:
        print("⚡ 快速命中")
        cache.set(question, quick_result, context)
        return quick_result
    
    # 3. 第2层：轻量级意图识别（传入历史）
    print("🔍 进入第2层...")
    decision = LightRouter.route(question, context, history)
    result = LightRouter.execute(decision, question, context, history)
    
    if isinstance(result, dict) and result.get('status') == 'defer':
        print("🧠 进入第3层（完整 Agent）...")
        answer = FullAgent.run(question, context, history)
        cache.set(question, answer, context)
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'ok':
        answer = result.get('answer')
        cache.set(question, answer, context)
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'unclear':
        return result.get('hint', '请补充更多信息')
    
    return str(result)


def _extract_context_from_history(history, context):
    """从对话历史中提取上下文"""
    if not history:
        return context
    
    import re
    
    # 从历史中提取房间名
    for msg in reversed(history):
        if msg.get('role') == 'assistant':
            content = msg.get('content', '')
            # 提取房间号
            match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', content)
            if match and not context.get('room_name'):
                context['room_name'] = match.group(1)
                break
    
    return context