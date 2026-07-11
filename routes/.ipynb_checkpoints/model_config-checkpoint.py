# routes/model_config.py
from flask import Blueprint, request, jsonify, render_template
from models import db, SystemConfig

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