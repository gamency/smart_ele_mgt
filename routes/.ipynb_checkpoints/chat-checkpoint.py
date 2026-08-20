# routes/chat.py
from flask import Blueprint, render_template, request, jsonify
from models import db, ChatSession, ChatMessage
from datetime import datetime
from agent.routing.router import route_question

bp = Blueprint('chat', __name__, url_prefix='/chat')


@bp.route('/api/sessions', methods=['GET'])
def get_sessions():
    sessions = ChatSession.query.order_by(ChatSession.updated_at.desc()).all()
    return jsonify([{
        'id': s.id,
        'title': s.title,
        'created_at': s.created_at.strftime('%Y-%m-%d %H:%M') if s.created_at else '',
        'updated_at': s.updated_at.strftime('%Y-%m-%d %H:%M') if s.updated_at else '',
        'message_count': len(s.messages) if s.messages else 0
    } for s in sessions])


@bp.route('/api/sessions', methods=['POST'])
def create_session():
    session = ChatSession(title='新对话')
    db.session.add(session)
    db.session.commit()
    return jsonify({
        'id': session.id,
        'title': session.title,
        'created_at': session.created_at.strftime('%Y-%m-%d %H:%M') if session.created_at else ''
    })


@bp.route('/api/sessions/<int:session_id>', methods=['DELETE'])
def delete_session(session_id):
    session = ChatSession.query.get_or_404(session_id)
    db.session.delete(session)
    db.session.commit()
    return jsonify({'status': 'ok'})


@bp.route('/api/sessions/<int:session_id>/messages', methods=['GET'])
def get_messages(session_id):
    messages = ChatMessage.query.filter_by(session_id=session_id).order_by(
        ChatMessage.created_at.asc()
    ).all()
    return jsonify([{
        'id': m.id,
        'role': m.role,
        'content': m.content,
        'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S') if m.created_at else ''
    } for m in messages])


@bp.route('/api/sessions/<int:session_id>/messages', methods=['POST'])
def send_message(session_id):
    data = request.get_json()
    user_message = data.get('message', '').strip()
    debug = data.get('debug', False)

    if not user_message:
        return jsonify({'error': '消息不能为空'}), 400

    session = ChatSession.query.get_or_404(session_id)

    user_msg = ChatMessage(session_id=session_id, role='user', content=user_message)
    db.session.add(user_msg)

    history = ChatMessage.query.filter_by(session_id=session_id).order_by(
        ChatMessage.created_at.asc()
    ).all()
    history_list = [{'role': m.role, 'content': m.content} for m in history[:-1]]

    steps = []
    try:
        if debug:
            answer, steps = route_question(user_message, {}, history_list, debug=True)
        else:
            answer = route_question(user_message, {}, history_list, debug=False)
    except Exception as e:
        answer = f"⚠️ 智能体处理出错：{str(e)}"
        steps = [{"type": "error", "content": str(e)}]

    assistant_msg = ChatMessage(session_id=session_id, role='assistant', content=answer)
    db.session.add(assistant_msg)

    if len(session.messages) <= 2:
        title = user_message[:20] + ('...' if len(user_message) > 20 else '')
        session.title = title

    session.updated_at = datetime.now()
    db.session.commit()

    response_data = {
        'id': assistant_msg.id,
        'role': assistant_msg.role,
        'content': assistant_msg.content,
        'created_at': assistant_msg.created_at.strftime('%Y-%m-%d %H:%M:%S') if assistant_msg.created_at else ''
    }

    if debug and steps:
        response_data['steps'] = steps

    return jsonify(response_data)


@bp.route('/api/sessions/<int:session_id>/title', methods=['PUT'])
def update_title(session_id):
    data = request.get_json()
    title = data.get('title', '').strip()
    if not title:
        return jsonify({'error': '标题不能为空'}), 400
    session = ChatSession.query.get_or_404(session_id)
    session.title = title
    db.session.commit()
    return jsonify({'status': 'ok'})


@bp.route('/')
def index():
    return render_template('chat/index.html')