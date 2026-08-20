# routes/chat.py
from flask import Blueprint, render_template, request, jsonify
from models import db, ChatSession, ChatMessage
from datetime import datetime
from agent.routing.router import route_question

bp = Blueprint('chat', __name__, url_prefix='/chat')


@bp.route('/')
def index():
    """智能助手主页面"""
    return render_template('chat/index.html')


@bp.route('/api/sessions', methods=['GET'])
def get_sessions():
    """获取所有会话列表"""
    sessions = ChatSession.query.order_by(ChatSession.updated_at.desc()).all()
    return jsonify([{
        'id': s.id,
        'title': s.title,
        'created_at': s.created_at.strftime('%Y-%m-%d %H:%M'),
        'updated_at': s.updated_at.strftime('%Y-%m-%d %H:%M'),
        'message_count': len(s.messages)
    } for s in sessions])


@bp.route('/api/sessions', methods=['POST'])
def create_session():
    """创建新会话"""
    session = ChatSession(title='新对话')
    db.session.add(session)
    db.session.commit()
    return jsonify({
        'id': session.id,
        'title': session.title,
        'created_at': session.created_at.strftime('%Y-%m-%d %H:%M')
    })


@bp.route('/api/sessions/<int:session_id>', methods=['DELETE'])
def delete_session(session_id):
    """删除会话"""
    session = ChatSession.query.get_or_404(session_id)
    db.session.delete(session)
    db.session.commit()
    return jsonify({'status': 'ok'})


@bp.route('/api/sessions/<int:session_id>/messages', methods=['GET'])
def get_messages(session_id):
    """获取会话的所有消息"""
    messages = ChatMessage.query.filter_by(session_id=session_id).order_by(
        ChatMessage.created_at.asc()
    ).all()
    return jsonify([{
        'id': m.id,
        'role': m.role,
        'content': m.content,
        'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S')
    } for m in messages])


@bp.route('/api/sessions/<int:session_id>/messages', methods=['POST'])
def send_message(session_id):
    """发送消息并获取智能体回复"""
    data = request.get_json()
    user_message = data.get('message', '').strip()
    
    if not user_message:
        return jsonify({'error': '消息不能为空'}), 400
    
    session = ChatSession.query.get_or_404(session_id)
    
    # 1. 保存用户消息
    user_msg = ChatMessage(
        session_id=session_id,
        role='user',
        content=user_message
    )
    db.session.add(user_msg)
    
    # 2. 获取历史消息（用于上下文）
    history = ChatMessage.query.filter_by(session_id=session_id).order_by(
        ChatMessage.created_at.asc()
    ).all()
    history_list = [{'role': m.role, 'content': m.content} for m in history]
    
    # 3. 调用智能体
    try:
        context = {}  # 可以从历史中提取房间名等
        answer = route_question(user_message, context, history_list)
    except Exception as e:
        answer = f"抱歉，处理出错了：{str(e)}"
    
    # 4. 保存助手回复
    assistant_msg = ChatMessage(
        session_id=session_id,
        role='assistant',
        content=answer
    )
    db.session.add(assistant_msg)
    
    # 5. 更新会话标题（如果是第一条消息）
    if len(session.messages) <= 2:
        # 用用户消息的前20个字符作为标题
        title = user_message[:20] + ('...' if len(user_message) > 20 else '')
        session.title = title
    
    session.updated_at = datetime.now()
    db.session.commit()
    
    return jsonify({
        'id': assistant_msg.id,
        'role': assistant_msg.role,
        'content': assistant_msg.content,
        'created_at': assistant_msg.created_at.strftime('%Y-%m-%d %H:%M:%S')
    })


@bp.route('/api/sessions/<int:session_id>/title', methods=['PUT'])
def update_title(session_id):
    """更新会话标题"""
    data = request.get_json()
    title = data.get('title', '').strip()
    if not title:
        return jsonify({'error': '标题不能为空'}), 400
    
    session = ChatSession.query.get_or_404(session_id)
    session.title = title
    db.session.commit()
    return jsonify({'status': 'ok'})