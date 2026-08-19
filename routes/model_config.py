# routes/model_config.py
from flask import Blueprint, request, jsonify, render_template
from models import db, SystemConfig, Room
from utils.config_utils import get_water_global_mode, set_water_global_mode, get_room_water_mode

bp = Blueprint('model_config', __name__, url_prefix='/api/config')


# ===== 抄表模型配置（已有） =====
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

@bp.route('/page')
def model_config_page():
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    model_type = config.config_value if config else 'ocr'
    return render_template('admin_model.html', model_type=model_type)


# ===== 水费模式 API（已有） =====
@bp.route('/water_global_mode', methods=['GET'])
def get_water_global_mode_api():
    return jsonify({
        'mode': get_water_global_mode()
    })

@bp.route('/water_global_mode', methods=['POST'])
def set_water_global_mode_api():
    data = request.get_json()
    mode = data.get('mode')
    if mode not in ['unified', 'separate']:
        return jsonify({'error': 'mode 必须是 unified 或 separate'}), 400
    
    set_water_global_mode(mode)
    
    return jsonify({
        'status': 'ok',
        'mode': mode,
        'message': f'全局水费模式已切换为: {"统一冷水价" if mode == "unified" else "冷热水分开计费"}'
    })

@bp.route('/room_water_mode/<int:room_id>', methods=['GET'])
def get_room_water_mode_api(room_id):
    room = Room.query.get_or_404(room_id)
    from utils.config_utils import get_water_global_mode
    return jsonify({
        'room_id': room.id,
        'room_name': room.name,
        'water_mode': room.water_mode or 'default',
        'effective_mode': room.water_mode if room.water_mode and room.water_mode != 'default' else get_water_global_mode(),
        'global_mode': get_water_global_mode()
    })

@bp.route('/room_water_mode/<int:room_id>', methods=['POST'])
def set_room_water_mode_api(room_id):
    try:
        room = Room.query.get_or_404(room_id)
        data = request.get_json()
        if data is None:
            return jsonify({'error': '请求体必须是 JSON'}), 400
        
        mode = data.get('mode')
        if mode not in ['default', 'unified', 'separate']:
            return jsonify({'error': 'mode 必须是 default, unified 或 separate'}), 400
        
        room.water_mode = mode
        db.session.commit()
        
        mode_labels = {
            'default': '跟随全局',
            'unified': '统一冷水价',
            'separate': '冷热水分开'
        }
        
        return jsonify({
            'status': 'ok',
            'room_id': room.id,
            'room_name': room.name,
            'water_mode': mode,
            'message': f'房间 {room.name} 水费模式已更新为: {mode_labels.get(mode, mode)}'
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


# ===== LLM 配置 API（新增） =====
@bp.route('/config/llm', methods=['GET'])
def get_llm_config():
    """获取 LLM 配置"""
    from utils.llm_client import get_llm_config_from_db
    config = get_llm_config_from_db()
    if config.get('api_key'):
        key = config['api_key']
        if len(key) > 8:
            config['api_key_display'] = key[:4] + '****' + key[-4:]
        else:
            config['api_key_display'] = '****'
    return jsonify(config)

@bp.route('/config/llm', methods=['POST'])
def set_llm_config():
    """保存 LLM 配置"""
    data = request.get_json()
    
    configs = {
        'llm_provider': data.get('provider', '方舟'),
        'llm_api_base': data.get('api_base', ''),
        'llm_api_key': data.get('api_key', ''),
        'llm_model': data.get('model', ''),
        'llm_temperature': str(data.get('temperature', 0.3)),
    }
    
    for key, value in configs.items():
        if key == 'llm_api_key' and not value:
            continue
        config = SystemConfig.query.filter_by(config_key=key).first()
        if config:
            config.config_value = value
        else:
            config = SystemConfig(config_key=key, config_value=value)
            db.session.add(config)
    
    db.session.commit()
    return jsonify({'status': 'ok'})

@bp.route('/config/llm/test', methods=['POST'])
def test_llm_config():
    """测试 LLM 连接"""
    from utils.llm_client import call_llm
    try:
        response = call_llm([
            {"role": "system", "content": "你是一个助手，只回答'连接成功'。"},
            {"role": "user", "content": "测试连接"}
        ])
        return jsonify({'status': 'ok', 'response': response})
    except Exception as e:
        return jsonify({'status': 'error', 'error': str(e)}), 500