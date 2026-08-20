# agent/api.py
"""
智能体 API 路由
"""

from flask import Blueprint, request, jsonify
from agent.routing.router import route_question
from agent.cache.cache import AgentCache

bp = Blueprint('assistant', __name__, url_prefix='/api/assistant')
cache = AgentCache()


@bp.route('/chat', methods=['POST'])
def chat():
    """智能体对话接口"""
    data = request.get_json()
    question = data.get('message', '').strip()
    history = data.get('history', [])
    
    if not question:
        return jsonify({'error': '请输入问题'}), 400
    
    # 提取上下文（从历史中）
    context = {}
    if history:
        import re
        for msg in reversed(history):
            if msg.get('role') == 'assistant':
                match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', msg.get('content', ''))
                if match and not context.get('room_name'):
                    context['room_name'] = match.group(1)
                    break
    
    try:
        # ===== 关键：传递 history =====
        answer = route_question(question, context, history)
        return jsonify({
            'response': answer,
            'context': context
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'response': f'抱歉，处理出错了：{str(e)}'
        }), 500

@bp.route('/clear_cache', methods=['POST'])
def clear_cache():
    """清空缓存"""
    from agent.routing.router import cache
    cache.clear()
    return jsonify({'status': 'ok', 'message': '缓存已清空'})