# agent/routing/router.py
"""
分层路由主入口
第1层 → 第2层 → 第3层（仅复杂问题）
"""

from agent.cache.cache import AgentCache
from agent.routing.quick_matcher import QuickMatcher
from agent.routing.light_router import LightRouter
from agent.routing.full_agent import FullAgent

cache = AgentCache()


def route_question(question, context=None):
    """
    分层路由主入口
    """
    if context is None:
        context = {}
    
    # 1. 检查缓存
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
    
    # 3. 第2层：轻量级意图识别
    print("🔍 进入第2层...")
    decision = LightRouter.route(question, context)
    result = LightRouter.execute(decision, question, context)
    
    if isinstance(result, dict) and result.get('status') == 'defer':
        print("🧠 进入第3层（完整 Agent）...")
        answer = FullAgent.run(question, context)
        cache.set(question, answer, context)
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'ok':
        answer = result.get('answer')
        cache.set(question, answer, context)
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'unclear':
        return result.get('hint', '请补充更多信息')
    
    return str(result)