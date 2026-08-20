# agent/routing/router.py
"""
分层路由主入口（支持 debug 模式）
"""

from agent.cache.cache import AgentCache
from agent.routing.quick_matcher import QuickMatcher
from agent.routing.light_router import LightRouter
from agent.routing.full_agent import FullAgent

cache = AgentCache()


def route_question(question, context=None, history=None, debug=False):
    """
    分层路由主入口
    :param question: 当前用户问题
    :param context: 当前上下文（房间、月份等）
    :param history: 对话历史列表
    :param debug: 是否返回详细步骤
    """
    if context is None:
        context = {}
    if history is None:
        history = []
    
    # 步骤收集
    steps = []
    
    # 从历史中提取上下文
    context = _extract_context_from_history(history, context)
    
    # 1. 检查缓存
    cached = cache.get(question, context)
    if cached:
        steps.append({"type": "cache", "content": "💾 命中缓存"})
        if debug:
            return cached, steps
        return cached
    
    # 2. 第1层：快速关键词匹配
    steps.append({"type": "quick_match", "content": "🔍 尝试快速关键词匹配..."})
    quick_result = QuickMatcher.match(question)
    if quick_result:
        steps.append({"type": "quick_match", "content": "⚡ 快速命中"})
        cache.set(question, quick_result, context)
        if debug:
            return quick_result, steps
        return quick_result
    else:
        steps.append({"type": "quick_match", "content": "❌ 未命中"})
    
    # 3. 第2层：轻量级意图识别
    steps.append({"type": "light_router", "content": "🔍 进入第2层（意图识别）..."})
    decision = LightRouter.route(question, context, history)
    steps.append({"type": "light_router", "content": f"📝 意图识别结果: {decision.get('type')}"})
    
    result = LightRouter.execute(decision, question, context, history, debug=True)
    
    if isinstance(result, dict) and result.get('status') == 'defer':
        steps.append({"type": "full_agent", "content": "🧠 进入第3层（完整 Agent）..."})
        answer = FullAgent.run(question, context, history, debug=True)
        steps.append({"type": "full_agent", "content": "✅ Agent 执行完成"})
        cache.set(question, answer, context)
        if debug:
            return answer, steps
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'ok':
        answer = result.get('answer')
        # 合并步骤（LightRouter 可能返回内部步骤）
        if result.get('steps'):
            steps.extend(result['steps'])
        steps.append({"type": "light_router", "content": "✅ 第2层完成"})
        cache.set(question, answer, context)
        if debug:
            return answer, steps
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'unclear':
        answer = result.get('hint', '请补充更多信息')
        steps.append({"type": "light_router", "content": f"⚠️ 需要用户补充信息"})
        if debug:
            return answer, steps
        return answer
    
    # 兜底
    answer = str(result)
    if debug:
        return answer, steps
    return answer


def _extract_context_from_history(history, context):
    """从对话历史中提取上下文"""
    if not history:
        return context
    import re
    for msg in reversed(history):
        if msg.get('role') == 'assistant':
            content = msg.get('content', '')
            match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', content)
            if match and not context.get('room_name'):
                context['room_name'] = match.group(1)
                break
    return context