# routes/setup.py
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from models import db, Room, MeterPoint, SystemConfig, MeterReading, DailyStat, TenancyRecord, RentBill, PaymentRecord
from datetime import date, datetime

bp = Blueprint('setup', __name__, url_prefix='/setup')

DEFAULT_TEMPLATE = [
    # 1楼：商铺 + 充电桩（公共设施）
    (1, [
        ('店铺A', '商铺'),
        ('店铺B', '商铺'),
        ('店铺C', '商铺'),
        ('充电桩', '公共用电'),
    ]),
    # 2-4楼：出租房
    (2, [
        ('201', '分户出租'), ('202', '分户出租'), ('203', '分户出租'),
        ('204', '分户出租'), ('205', '分户出租'), ('206', '分户出租')
    ]),
    (3, [
        ('301', '分户出租'), ('302', '分户出租'), ('303', '分户出租'),
        ('304', '分户出租'), ('305', '分户出租'), ('306', '分户出租')
    ]),
    (4, [
        ('401', '分户出租'), ('402', '分户出租'), ('403', '分户出租'),
        ('404', '分户出租'), ('405', '分户出租'), ('406', '分户出租')
    ]),
    # 5楼：房东自住 + 楼梯照明（公共设施）
    (5, [
        ('房东自住', '房东自住'),
    ]),
    # 顶楼设备间 (999)
    (999, [
        ('电梯', '公共用电'),
        ('空气能', '公共用电'),
        ('太阳能', '公共用电'),
    ]),
]


@bp.route('/')
def index():
    """系统设置首页"""
    room_count = Room.query.count()
    if room_count == 0:
        flash('⚠️ 系统尚未初始化，请先配置楼栋结构', 'warning')
        return redirect(url_for('setup.step1'))
    return redirect(url_for('setup.dashboard'))


# routes/setup.py - 修改 dashboard 函数

@bp.route('/dashboard')
def dashboard():
    """系统设置仪表板"""
    from utils.llm_client import get_llm_config_from_db
    from utils.config_utils import get_water_global_mode
    
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    floors = sorted(set(r.floor for r in rooms))
    
    # 模型配置
    model_config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    model_label = 'OCR' if (not model_config or model_config.config_value == 'ocr') else '大模型'
    
    # LLM 配置（新增）
    llm_config = get_llm_config_from_db()
    
    # 水费全局模式
    water_global_mode = get_water_global_mode()
    
    return render_template('setup/dashboard.html',
                         rooms=rooms,
                         floors=floors,
                         total_rooms=len(rooms),
                         model_label=model_label,
                         llm_config=llm_config,  # ← 新增
                         water_global_mode=water_global_mode)


@bp.route('/step1', methods=['GET', 'POST'])
def step1():
    if request.method == 'POST':
        session['building_name'] = request.form.get('building_name', '我的楼栋')
        session['total_floors'] = request.form.get('total_floors', '5')
        return redirect(url_for('setup.step2'))
    return render_template('setup/step1.html')


@bp.route('/step2', methods=['GET', 'POST'])
def step2():
    if request.method == 'POST':
        mode = request.form.get('mode', 'template')
        session['setup_mode'] = mode
        if mode == 'template':
            return redirect(url_for('setup.template'))
        else:
            return redirect(url_for('setup.custom'))
    return render_template('setup/step2.html')


@bp.route('/template', methods=['GET', 'POST'])
def template():
    if request.method == 'POST':
        apply_default_template()
        flash('默认模板已应用！', 'success')
        return redirect(url_for('setup.step3'))
    return render_template('setup/template.html', template=DEFAULT_TEMPLATE)


@bp.route('/custom', methods=['GET', 'POST'])
def custom():
    total_floors = int(session.get('total_floors', 5))
    if request.method == 'POST':
        save_custom_config(request.form, total_floors)
        flash('自定义配置已保存！', 'success')
        return redirect(url_for('setup.step3'))
    return render_template('setup/custom.html', floors=range(1, total_floors + 1))


@bp.route('/step3', methods=['GET', 'POST'])
def step3():
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
    # 获取当前水费配置（如果有）
    cold_water_price = SystemConfig.query.filter_by(config_key='cold_water_price').first()
    hot_water_price = SystemConfig.query.filter_by(config_key='hot_water_price').first()
    cold_price = float(cold_water_price.config_value) if cold_water_price else 4.0
    hot_price = float(hot_water_price.config_value) if hot_water_price else 5.0
    
    if request.method == 'POST':
        default_price_str = request.form.get('default_price', '1.0')
        try:
            default_price = float(default_price_str) if default_price_str.strip() else 1.0
        except ValueError:
            default_price = 1.0
        
        # ===== 获取水费价格 =====
        cold_water_str = request.form.get('cold_water_price', '4.0')
        hot_water_str = request.form.get('hot_water_price', '5.0')
        try:
            cold_water_price_val = float(cold_water_str) if cold_water_str.strip() else 4.0
        except ValueError:
            cold_water_price_val = 4.0
        try:
            hot_water_price_val = float(hot_water_str) if hot_water_str.strip() else 5.0
        except ValueError:
            hot_water_price_val = 5.0
        
        # 保存水费配置
        cold_config = SystemConfig.query.filter_by(config_key='cold_water_price').first()
        if cold_config:
            cold_config.config_value = str(cold_water_price_val)
        else:
            cold_config = SystemConfig(config_key='cold_water_price', config_value=str(cold_water_price_val))
            db.session.add(cold_config)
        
        hot_config = SystemConfig.query.filter_by(config_key='hot_water_price').first()
        if hot_config:
            hot_config.config_value = str(hot_water_price_val)
        else:
            hot_config = SystemConfig(config_key='hot_water_price', config_value=str(hot_water_price_val))
            db.session.add(hot_config)

        for room in rooms:
            # 电价和底数
            initial_str = request.form.get(f'initial_{room.id}', '0')
            try:
                room.initial_reading = float(initial_str) if initial_str.strip() else 0.0
            except ValueError:
                room.initial_reading = 0.0

            price_str = request.form.get(f'price_{room.id}', '')
            try:
                room.price_per_kwh = float(price_str) if price_str.strip() else default_price
            except ValueError:
                room.price_per_kwh = default_price

            # 初始状态
            status_val = request.form.get(f'status_{room.id}', '空置')
            if status_val in ['空置', '分户出租', '商铺出租', '房东自住']:
                room.room_type = status_val
            
            # 根据房间类型设置 cost_owner
            if room.room_type in ['分户出租', '商铺出租']:
                room.cost_owner = 'tenant'
            else:
                room.cost_owner = 'landlord'

        db.session.commit()
        flash(f'🎉 系统初始化完成！冷水单价: ¥{cold_water_price_val}/吨，热水单价: ¥{hot_water_price_val}/吨', 'success')
        return redirect(url_for('main.index'))
    
    return render_template('setup/step3.html', 
                         rooms=rooms, 
                         cold_water_price=cold_price,
                         hot_water_price=hot_price)

@bp.route('/model')
def model_config():
    """模型配置页面"""
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    current_model = config.config_value if config else 'ocr'
    return render_template('setup/model_config.html', current_model=current_model)


@bp.route('/model/update', methods=['POST'])
def update_model_config():
    model_type = request.form.get('model_type')
    if model_type not in ['ocr', 'llm']:
        flash('无效的模型类型', 'danger')
        return redirect(url_for('setup.model_config'))
    
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    if config:
        config.config_value = model_type
    else:
        config = SystemConfig(config_key='meter_reading_model', config_value=model_type)
        db.session.add(config)
    db.session.commit()
    flash(f'✅ 模型已切换为: {"大模型" if model_type == "llm" else "OCR"}', 'success')
    return redirect(url_for('setup.model_config'))


@bp.route('/reset', methods=['POST'])
def reset():
    """重置系统（清空所有数据）"""
    if request.form.get('confirm') != 'YES':
        flash('请输入 YES 确认重置', 'danger')
        return redirect(url_for('setup.dashboard'))
    
    # 清空所有业务表（保留系统配置）
    db.session.query(MeterReading).delete()
    db.session.query(DailyStat).delete()
    db.session.query(Room).delete()
    db.session.query(TenancyRecord).delete()
    db.session.query(RentBill).delete()
    db.session.query(PaymentRecord).delete()
    db.session.commit()
    flash('系统已重置，请重新初始化', 'success')
    return redirect(url_for('setup.step1'))


# ---------- 辅助函数 ----------
def apply_default_template():
    today = date.today()
    Room.query.delete()
    for floor, rooms_data in DEFAULT_TEMPLATE:
        for i, (name, rtype) in enumerate(rooms_data):
            room = Room(
                floor=floor,
                name=name,
                room_type=rtype,
                initial_reading=0,
                initial_date=today,
                sort_order=i,
                status='active'
            )
            db.session.add(room)
    db.session.commit()


def save_custom_config(form, total_floors):
    today = date.today()
    Room.query.delete()
    for floor in range(0, total_floors + 1):
        floor_key = f'floor_{floor}'
        count_str = form.get(f'{floor_key}_count', '0')
        try:
            count = int(count_str) if count_str.strip() else 0
        except ValueError:
            count = 0
        for i in range(count):
            name = form.get(f'{floor_key}_name_{i}', f'{floor}层-{i+1}')
            rtype = form.get(f'{floor_key}_type_{i}', '分户出租')
            room = Room(
                floor=floor,
                name=name,
                room_type=rtype,
                initial_reading=0,
                initial_date=today,
                sort_order=i,
                status='active'
            )
            db.session.add(room)
    db.session.commit()

# routes/setup.py
@bp.route('/room/<int:room_id>/edit', methods=['GET', 'POST'])
def edit_room(room_id):
    """编辑房间名称"""
    room = Room.query.get_or_404(room_id)
    if request.method == 'POST':
        new_name = request.form.get('name', '').strip()
        if new_name:
            room.name = new_name
            db.session.commit()
            flash(f'房间 "{room.name}" 已更新为 "{new_name}"', 'success')
        else:
            flash('房间名称不能为空', 'danger')
        return redirect(url_for('setup.dashboard'))
    
    return render_template('setup/edit_room.html', room=room)


@bp.route('/room/<int:room_id>/update', methods=['POST'])
def update_room_name(room_id):
    """API方式更新房间名称（用于行内编辑）"""
    room = Room.query.get_or_404(room_id)
    data = request.get_json()
    new_name = data.get('name', '').strip()
    if new_name:
        room.name = new_name
        db.session.commit()
        return jsonify({'status': 'ok', 'new_name': room.name})
    return jsonify({'status': 'error', 'message': '房间名称不能为空'}), 400

