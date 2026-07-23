# routes/water_meter.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for
from models import db, Room, Meter, MeterReading, ResourceType
from datetime import datetime
import uuid

# bp = Blueprint('water_meter', __name__, url_prefix='/water')
bp = Blueprint('water_meter', __name__, url_prefix='/water-meter')  # 改为 /water-meter


# ========== 页面路由 ==========
@bp.route('/')
def index():
    """水表管理首页"""
    return render_template('water_meter/index.html')


@bp.route('/meters')
def meter_list():
    """水表列表"""
    meters = Meter.query.filter(Meter.resource_type.in_(['cold_water', 'hot_water'])).all()
    rooms = Room.query.filter_by(status='active').all()
    return render_template('water_meter/meters.html', meters=meters, rooms=rooms)


@bp.route('/readings')
def reading_list():
    """水表读数记录"""
    room_id = request.args.get('room_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    query = MeterReading.query.filter(MeterReading.resource_type.in_(['cold_water', 'hot_water']))
    
    if room_id:
        query = query.filter(MeterReading.room_id == room_id)
    if start_date:
        query = query.filter(MeterReading.reading_date >= datetime.strptime(start_date, '%Y-%m-%d').date())
    if end_date:
        query = query.filter(MeterReading.reading_date <= datetime.strptime(end_date, '%Y-%m-%d').date())
    
    readings = query.order_by(MeterReading.reading_date.desc()).limit(100).all()
    rooms = Room.query.filter_by(status='active').all()
    return render_template('water_meter/readings.html', readings=readings, rooms=rooms)


# @bp.route('/smart')
# def smart_photo():
#     """智能抄表（水表）- 复用电表智能识别逻辑"""
#     resource_type = request.args.get('type', 'cold_water')
#     if resource_type not in ['cold_water', 'hot_water']:
#         resource_type = 'cold_water'
    
#     resource_name = '冷水' if resource_type == 'cold_water' else '热水'
    
#     # 获取房间列表（用于下拉选择）
#     rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
#     return render_template('water_meter/smart_photo.html', 
#                          rooms=rooms,
#                          resource_type=resource_type,
#                          resource_name=resource_name)

@bp.route('/smart')
def smart_photo():
    """水表智能抄表 - 重定向到统一智能抄表页面"""
    resource_type = request.args.get('type', 'cold_water')
    return redirect(url_for('smart_meter.photo', type=resource_type))


@bp.route('/manual')
def manual_input():
    """手动录入（水表）"""
    rooms = Room.query.filter_by(status='active').all()
    resource_types = ResourceType.query.filter(ResourceType.code.in_(['cold_water', 'hot_water'])).all()
    return render_template('water_meter/manual_input.html', rooms=rooms, resource_types=resource_types, now=datetime.now())


# ========== API 路由 ==========
@bp.route('/api/meters', methods=['GET'])
def api_get_meters():
    """获取所有水表"""
    room_id = request.args.get('room_id', type=int)
    query = Meter.query.filter(Meter.resource_type.in_(['cold_water', 'hot_water']))
    if room_id:
        query = query.filter(Meter.room_id == room_id)
    
    meters = query.all()
    return jsonify([{
        'id': m.id,
        'room_id': m.room_id,
        'room_name': m.room.name if m.room else '未知',
        'resource_type': m.resource_type,
        'resource_name': '冷水表' if m.resource_type == 'cold_water' else '热水表',
        'meter_number': m.meter_number,
        'initial_reading': m.initial_reading,
        'current_reading': m.current_reading,
        'current_reading_date': m.current_reading_date.strftime('%Y-%m-%d') if m.current_reading_date else None,
        'unit_price': m.unit_price,
        'status': m.status
    } for m in meters])


@bp.route('/api/meters', methods=['POST'])
def api_create_meter():
    """新增水表"""
    data = request.get_json()
    room_id = data.get('room_id')
    resource_type = data.get('resource_type')  # cold_water / hot_water
    meter_number = data.get('meter_number', '')
    initial_reading = data.get('initial_reading', 0)
    unit_price = data.get('unit_price')
    
    if not room_id or not resource_type:
        return jsonify({'error': '房间和资源类型不能为空'}), 400
    
    room = Room.query.get(room_id)
    if not room:
        return jsonify({'error': '房间不存在'}), 404
    
    meter = Meter(
        room_id=room_id,
        resource_type=resource_type,
        meter_number=meter_number,
        initial_reading=initial_reading,
        current_reading=initial_reading,
        current_reading_date=datetime.now().date(),
        unit_price=unit_price,
        status='active'
    )
    db.session.add(meter)
    db.session.commit()
    
    return jsonify({'status': 'ok', 'id': meter.id})


@bp.route('/api/meters/<int:meter_id>', methods=['PUT'])
def api_update_meter(meter_id):
    """更新水表"""
    data = request.get_json()
    meter = Meter.query.get(meter_id)
    if not meter:
        return jsonify({'error': '水表不存在'}), 404
    
    if 'meter_number' in data:
        meter.meter_number = data['meter_number']
    if 'unit_price' in data:
        meter.unit_price = data['unit_price']
    if 'status' in data:
        meter.status = data['status']
    
    meter.updated_at = datetime.now()
    db.session.commit()
    return jsonify({'status': 'ok'})


@bp.route('/api/meters/<int:meter_id>/replace', methods=['POST'])
def api_replace_meter(meter_id):
    """换表"""
    data = request.get_json()
    old_meter = Meter.query.get(meter_id)
    if not old_meter:
        return jsonify({'error': '水表不存在'}), 404
    
    new_initial_reading = data.get('new_initial_reading')
    old_final_reading = data.get('old_final_reading')
    replacement_date = data.get('replacement_date')
    reason = data.get('reason', '')
    
    if new_initial_reading is None or old_final_reading is None:
        return jsonify({'error': '需要新旧水表读数'}), 400
    
    # 创建新水表
    new_meter = Meter(
        room_id=old_meter.room_id,
        resource_type=old_meter.resource_type,
        meter_number=data.get('new_meter_number', ''),
        initial_reading=new_initial_reading,
        current_reading=new_initial_reading,
        current_reading_date=datetime.strptime(replacement_date, '%Y-%m-%d').date() if replacement_date else datetime.now().date(),
        unit_price=old_meter.unit_price,
        status='active'
    )
    db.session.add(new_meter)
    db.session.flush()
    
    # 记录换表
    from models import MeterReplacement
    replacement = MeterReplacement(
        room_id=old_meter.room_id,
        old_meter_id=old_meter.id,
        new_meter_id=new_meter.id,
        old_final_reading=old_final_reading,
        new_initial_reading=new_initial_reading,
        replacement_date=datetime.strptime(replacement_date, '%Y-%m-%d').date() if replacement_date else datetime.now().date(),
        reason=reason
    )
    db.session.add(replacement)
    
    # 旧表标记为已替换
    old_meter.status = 'replaced'
    old_meter.current_reading = old_final_reading
    old_meter.current_reading_date = datetime.strptime(replacement_date, '%Y-%m-%d').date() if replacement_date else datetime.now().date()
    
    db.session.commit()
    return jsonify({'status': 'ok', 'new_meter_id': new_meter.id})


@bp.route('/api/readings', methods=['POST'])
def api_add_reading():
    """手动录入水表读数（自动创建水表）"""
    data = request.get_json()
    room_id = data.get('room_id')
    resource_type = data.get('resource_type')
    reading_value = data.get('reading_value')
    reading_date = data.get('reading_date')
    meter_id = data.get('meter_id')
    
    if not all([room_id, resource_type, reading_value, reading_date]):
        return jsonify({'error': '参数不完整'}), 400
    
    # 查找水表
    meter = None
    if meter_id:
        meter = Meter.query.get(meter_id)
    else:
        meter = Meter.query.filter_by(
            room_id=room_id,
            resource_type=resource_type,
            status='active'
        ).first()
    
    # 如果找不到，自动创建
    if not meter:
        meter = Meter(
            room_id=room_id,
            resource_type=resource_type,
            meter_number=f"auto_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            initial_reading=reading_value,
            current_reading=reading_value,
            current_reading_date=datetime.strptime(reading_date, '%Y-%m-%d').date(),
            unit_price=None,
            status='active'
        )
        db.session.add(meter)
        db.session.flush()  # 获取 id
    
    read_date = datetime.strptime(reading_date, '%Y-%m-%d').date()
    
    # 创建读数记录
    reading = MeterReading(
        room_id=room_id,
        reading_date=read_date,
        point_id=0,
        reading_value=reading_value,
        resource_type=resource_type,
        meter_id=meter.id,
        source='manual',
        confirmed=True,
        updated_by='system'
    )
    db.session.add(reading)
    
    # 更新水表当前读数
    meter.current_reading = reading_value
    meter.current_reading_date = read_date
    meter.updated_at = datetime.now()
    
    db.session.commit()
    return jsonify({'status': 'ok', 'id': reading.id, 'meter_created': True})


@bp.route('/api/readings', methods=['GET'])
def api_get_readings():
    """获取水表读数记录"""
    room_id = request.args.get('room_id', type=int)
    resource_type = request.args.get('resource_type')
    limit = request.args.get('limit', 50, type=int)
    
    query = MeterReading.query.filter(MeterReading.resource_type.in_(['cold_water', 'hot_water']))
    if room_id:
        query = query.filter(MeterReading.room_id == room_id)
    if resource_type:
        query = query.filter(MeterReading.resource_type == resource_type)
    
    readings = query.order_by(MeterReading.reading_date.desc()).limit(limit).all()
    
    return jsonify([{
        'id': r.id,
        'room_id': r.room_id,
        'room_name': r.room.name if r.room else '未知',
        'resource_type': r.resource_type,
        'resource_name': '冷水' if r.resource_type == 'cold_water' else '热水',
        'reading_value': r.reading_value,
        'reading_date': r.reading_date.strftime('%Y-%m-%d'),
        'source': r.source,
        'meter_id': r.meter_id
    } for r in readings])

@bp.route('/manual')
def manual_input():
    """手动录入（水表）- 表格形式，支持所有房间一起录入"""
    today = datetime.now().date()
    reading_date = request.args.get('date')
    if reading_date:
        reading_date = datetime.strptime(reading_date, '%Y-%m-%d').date()
    else:
        reading_date = today
    
    # 获取所有活跃房间
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
    # 获取该日期的已有读数
    existing_readings = {}
    for room in rooms:
        # 冷水
        cold = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.reading_date == reading_date,
            MeterReading.resource_type == 'cold_water'
        ).first()
        # 热水
        hot = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.reading_date == reading_date,
            MeterReading.resource_type == 'hot_water'
        ).first()
        existing_readings[room.id] = {
            'cold': cold.reading_value if cold else None,
            'hot': hot.reading_value if hot else None
        }
    
    return render_template('water_meter/manual_input.html',
                         rooms=rooms,
                         reading_date=reading_date,
                         existing_readings=existing_readings)


@bp.route('/manual/save', methods=['POST'])
def manual_save():
    """保存手动录入的水表读数"""
    reading_date = datetime.strptime(request.form.get('reading_date'), '%Y-%m-%d').date()
    user = session.get('username', 'system')
    
    for key, value in request.form.items():
        if not key.startswith('reading_'):
            continue
        # 格式: reading_{room_id}_{type}  type: cold / hot
        parts = key.split('_')
        if len(parts) != 3:
            continue
        try:
            room_id = int(parts[1])
            resource_type = parts[2]  # cold 或 hot
            if resource_type not in ['cold', 'hot']:
                continue
        except ValueError:
            continue
        
        value_str = value.strip()
        if not value_str:
            continue
        try:
            reading_value = float(value_str)
        except ValueError:
            continue
        
        # 确定完整的 resource_type
        full_type = 'cold_water' if resource_type == 'cold' else 'hot_water'
        
        # 查找或创建
        existing = MeterReading.query.filter_by(
            room_id=room_id,
            reading_date=reading_date,
            resource_type=full_type
        ).first()
        
        if existing:
            existing.reading_value = reading_value
            existing.updated_at = datetime.now()
            existing.updated_by = user
        else:
            new_reading = MeterReading(
                room_id=room_id,
                reading_date=reading_date,
                point_id=0,
                reading_value=reading_value,
                resource_type=full_type,
                source='manual',
                updated_by=user,
                confirmed=True
            )
            db.session.add(new_reading)
    
    db.session.commit()
    flash(f'{reading_date} 水表读数已保存', 'success')
    return redirect(url_for('water_meter.manual_input', date=reading_date.strftime('%Y-%m-%d')))