# agent/routing/router.py
"""
分层路由主入口（支持 debug 模式 + 详细步骤收集）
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
    :return: 如果 debug=True，返回 (answer, steps)；否则只返回 answer
    """
    if context is None:
        context = {}
    if history is None:
        history = []
    
    steps = []
    
    # 从历史中提取上下文
    context = _extract_context_from_history(history, context)
    
    # ============================================================
    # 第1层：缓存检查
    # ============================================================
    layer1 = {
        "layer": 1,
        "name": "缓存检查",
        "icon": "💾",
        "input": f"问题: {question[:80]}{'...' if len(question) > 80 else ''}",
        "output": None,
        "status": "processing"
    }
    
    cached = cache.get(question, context)
    if cached:
        layer1["output"] = "✅ 命中缓存，直接返回"
        layer1["status"] = "hit"
        steps.append(layer1)
        if debug:
            return cached, steps
        return cached
    else:
        layer1["output"] = "❌ 未命中"
        layer1["status"] = "miss"
        steps.append(layer1)
    
    # ============================================================
    # 第2层：快速关键词匹配
    # ============================================================
    layer2 = {
        "layer": 2,
        "name": "快速关键词匹配",
        "icon": "⚡",
        "input": f"问题: {question}",
        "output": None,
        "status": "processing"
    }
    
    quick_result = QuickMatcher.match(question)
    if quick_result:
        layer2["output"] = f"✅ 命中关键词，直接回答: {quick_result[:80]}{'...' if len(quick_result) > 80 else ''}"
        layer2["status"] = "hit"
        steps.append(layer2)
        cache.set(question, quick_result, context)
        if debug:
            return quick_result, steps
        return quick_result
    else:
        layer2["output"] = "❌ 未命中任何关键词"
        layer2["status"] = "miss"
        steps.append(layer2)
    
    # ============================================================
    # 第3层：意图识别
    # ============================================================
    decision, intent_step = LightRouter.route(question, context, history)
    steps.append(intent_step)
    
    # ============================================================
    # 第4-6层：执行工具 / 读取Wiki / 生成回答
    # ============================================================
    result = LightRouter.execute(decision, question, context, history, debug=True)
    
    # 如果 execute 返回了工具调用步骤和回答步骤，追加
    if isinstance(result, dict):
        if result.get('tool_step'):
            steps.append(result['tool_step'])
        if result.get('wiki_step'):
            steps.append(result['wiki_step'])
        if result.get('answer_step'):
            steps.append(result['answer_step'])
    
    # ============================================================
    # 处理 defer（包括 complex 和 wiki_miss）
    # ============================================================
    if isinstance(result, dict) and result.get('status') == 'defer':
        defer_reason = result.get('reason', 'unknown')
        
        # ===== wiki_miss：Wiki 未命中，转入 Full Agent =====
        if defer_reason == 'wiki_miss':
            if debug:
                # 记录 Wiki 未命中的步骤
                steps.append({
                    "layer": 7,
                    "name": "Wiki 未命中 → 转入 Full Agent",
                    "icon": "🔄",
                    "input": f"分类: {result.get('category', '未知')}",
                    "output": "Wiki 未找到相关内容，转入完整 Agent 处理",
                    "status": "processing"
                })
                
                answer, agent_steps = FullAgent.run(question, context, history, debug=True)
                
                if agent_steps:
                    for agent_step in agent_steps:
                        if 'layer' not in agent_step:
                            agent_step['layer'] = 7
                        steps.append(agent_step)
                
                steps.append({
                    "layer": 7,
                    "name": "完整 Agent 完成",
                    "icon": "✅",
                    "input": None,
                    "output": "Agent 执行完成",
                    "status": "success"
                })
                
                cache.set(question, answer, context)
                return answer, steps
            
            elif defer_reason == 'wiki_insufficient':
                if debug:
                    steps.append({
                        "layer": 7,
                        "name": "Wiki 内容不足 → 转入 Full Agent",
                        "icon": "🔄",
                        "input": f"原因: {result.get('message', '未知')}",
                        "output": "Wiki 内容不足以回答，转入完整 Agent 处理",
                        "status": "processing"
                    })
                    
                    answer, agent_steps = FullAgent.run(question, context, history, debug=True)
                    if agent_steps:
                        for agent_step in agent_steps:
                            if 'layer' not in agent_step:
                                agent_step['layer'] = 7
                                steps.append(agent_step)
                    steps.append({
                        "layer": 7,
                        "name": "完整 Agent 完成",
                        "icon": "✅",
                        "input": None,
                        "output": "Agent 执行完成",
                        "status": "success"
                    })
                    
                    cache.set(question, answer, context)
                    return answer, steps
            else:
                answer = FullAgent.run(question, context, history, debug=False)
                cache.set(question, answer, context)
                return answer
        
        # ===== complex：复杂问题，转入 Full Agent =====
        elif defer_reason == 'complex':
            if debug:
                answer, agent_steps = FullAgent.run(question, context, history, debug=True)
                
                if agent_steps:
                    for agent_step in agent_steps:
                        if 'layer' not in agent_step:
                            agent_step['layer'] = 7
                        steps.append(agent_step)
                
                steps.append({
                    "layer": 7,
                    "name": "完整 Agent 完成",
                    "icon": "✅",
                    "input": None,
                    "output": "Agent 执行完成",
                    "status": "success"
                })
                
                cache.set(question, answer, context)
                return answer, steps
            else:
                answer = FullAgent.run(question, context, history, debug=False)
                cache.set(question, answer, context)
                return answer
        
        # 其他 defer 原因，兜底
        else:
            if debug:
                answer = result.get('message', '处理失败，请重试')
                return answer, steps
            return result.get('message', '处理失败，请重试')
    
    # ============================================================
    # 正常返回
    # ============================================================
    if isinstance(result, dict) and result.get('status') == 'ok':
        answer = result.get('answer')
        cache.set(question, answer, context)
        if debug:
            return answer, steps
        return answer
    
    if isinstance(result, dict) and result.get('status') == 'unclear':
        answer = result.get('hint', '请补充更多信息')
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