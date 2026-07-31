# routes/model_config.py
from flask import Blueprint, request, jsonify, render_template
from models import db, SystemConfig, Room

bp = Blueprint('model_config', __name__, url_prefix='/api/config')

@bp.route('/model', methods=['GET'])
def get_model_config():
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    return jsonify({
        'model_type': config.config_value if config else 'ocr'
    })

@bp.route('/model', methods=['POST'])
def update_model_config():
    data = request.get_json()
    model_type = data.get('model_type')
    if model_type not in ['ocr', 'llm']:
        return jsonify({'error': '无效的模型类型'}), 400
    
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    if config:
        config.config_value = model_type
    else:
        config = SystemConfig(config_key='meter_reading_model', config_value=model_type)
        db.session.add(config)
    db.session.commit()
    
    return jsonify({'status': 'ok', 'model_type': model_type})


# ===== 管理页面 =====
@bp.route('/page')
def model_config_page():
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    model_type = config.config_value if config else 'ocr'
    return render_template('admin_model.html', model_type=model_type)

# routes/model_config.py

@bp.route('/water_global_mode', methods=['GET'])
def get_water_global_mode_api():
    """获取全局水费模式"""
    from utils.config_utils import get_water_global_mode
    return jsonify({
        'mode': get_water_global_mode()
    })

@bp.route('/water_global_mode', methods=['POST'])
def set_water_global_mode_api():
    """设置全局水费模式"""
    data = request.get_json()
    mode = data.get('mode')
    if mode not in ['unified', 'separate']:
        return jsonify({'error': 'mode 必须是 unified 或 separate'}), 400
    
    from utils.config_utils import set_water_global_mode
    set_water_global_mode(mode)
    
    return jsonify({
        'status': 'ok',
        'mode': mode,
        'message': f'全局水费模式已切换为: {"统一冷水价" if mode == "unified" else "冷热水分开计费"}'
    })

@bp.route('/room_water_mode/<int:room_id>', methods=['GET'])
def get_room_water_mode_api(room_id):
    """获取房间水费模式"""
    room = Room.query.get_or_404(room_id)
    from utils.config_utils import get_room_water_mode, get_water_global_mode
    return jsonify({
        'room_id': room.id,
        'room_name': room.name,
        'water_mode': room.water_mode or 'default',
        'effective_mode': get_room_water_mode(room),
        'global_mode': get_water_global_mode()
    })

@bp.route('/room_water_mode/<int:room_id>', methods=['POST'])
def set_room_water_mode_api(room_id):
    """设置房间水费模式"""
    room = Room.query.get_or_404(room_id)
    data = request.get_json()
    mode = data.get('mode')
    
    if mode not in ['default', 'unified', 'separate']:
        return jsonify({'error': 'mode 必须是 default, unified 或 separate'}), 400
    
    room.water_mode = mode
    db.session.commit()
    
    return jsonify({
        'status': 'ok',
        'room_id': room.id,
        'room_name': room.name,
        'water_mode': mode,
        'message': f'房间 {room.name} 水费模式已更新'
    })