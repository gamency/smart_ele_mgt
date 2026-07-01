from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from models import db, Room, MeterPoint
from datetime import datetime, date

bp = Blueprint('admin', __name__, url_prefix='/admin')

DEFAULT_TEMPLATE = [
    (1, [
        ('店铺A', '商铺'), ('店铺B', '商铺'), ('店铺C', '商铺'), ('充电桩', '公共用电')
    ]),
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
    (5, [
        ('房东自住', '房东自住'), ('空气能', '公共用电'), ('太阳能', '公共用电')
    ]),
    (0, [
        ('电梯', '公共用电')
    ])
]

@bp.route('/setup', methods=['GET', 'POST'])
def setup():
    step = request.args.get('step', '1')
    
    if step == '1':
        if request.method == 'POST':
            session['building_name'] = request.form.get('building_name', '我的楼栋')
            session['total_floors'] = request.form.get('total_floors', '5')
            return redirect(url_for('admin.setup', step='2'))
        return render_template('setup_step1.html')
    
    elif step == '2':
        if request.method == 'POST':
            mode = request.form.get('mode', 'template')
            session['setup_mode'] = mode
            if mode == 'template':
                return redirect(url_for('admin.setup', step='template'))
            else:
                return redirect(url_for('admin.setup', step='custom'))
        return render_template('setup_step2.html')
    
    elif step == 'template':
        if request.method == 'POST':
            apply_default_template()
            flash('默认模板已应用！', 'success')
            return redirect(url_for('admin.setup', step='price'))
        return render_template('setup_template.html', template=DEFAULT_TEMPLATE)
    
    elif step == 'custom':
        total_floors = int(session.get('total_floors', 5))
        if request.method == 'POST':
            save_custom_config(request.form, total_floors)
            flash('自定义配置已保存！', 'success')
            return redirect(url_for('admin.setup', step='price'))
        return render_template('setup_custom.html', floors=range(1, total_floors + 1))
    
    elif step == 'price':
        rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
        if request.method == 'POST':
            # 处理默认电价（可能为空）
            default_price_str = request.form.get('default_price', '1.0')
            try:
                default_price = float(default_price_str) if default_price_str.strip() else 1.0
            except ValueError:
                default_price = 1.0
            
            for room in rooms:
                # 处理初始底数（可能为空）
                initial_str = request.form.get(f'initial_{room.id}', '0')
                try:
                    room.initial_reading = float(initial_str) if initial_str.strip() else 0.0
                except ValueError:
                    room.initial_reading = 0.0
                
                # 处理单独电价（可能为空，用默认）
                price_str = request.form.get(f'price_{room.id}', '')
                try:
                    room.price_per_kwh = float(price_str) if price_str.strip() else default_price
                except ValueError:
                    room.price_per_kwh = default_price
            
            db.session.commit()
            flash('初始化完成！系统已就绪。', 'success')
            return redirect(url_for('main.index'))
        return render_template('setup_price.html', rooms=rooms)
    
    return redirect(url_for('admin.setup', step='1'))

def apply_default_template():
    today = date.today()
    for floor, rooms_data in DEFAULT_TEMPLATE:
        for i, (name, rtype) in enumerate(rooms_data):
            room = Room(
                floor=floor,
                name=name,
                room_type=rtype,
                initial_reading=0,
                initial_date=today,
                sort_order=i
            )
            db.session.add(room)
    db.session.commit()

def save_custom_config(form, total_floors):
    today = date.today()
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
                sort_order=i
            )
            db.session.add(room)
    db.session.commit()

@bp.route('/rooms')
def room_list():
    rooms = Room.query.order_by(Room.floor, Room.sort_order).all()
    return render_template('admin_rooms.html', rooms=rooms)

@bp.route('/room/<int:room_id>/edit', methods=['GET', 'POST'])
def edit_room(room_id):
    room = Room.query.get_or_404(room_id)
    if request.method == 'POST':
        room.name = request.form.get('name', room.name)
        room.room_type = request.form.get('room_type', room.room_type)
        
        # 处理电价（可能为空）
        price_str = request.form.get('price_per_kwh', str(room.price_per_kwh))
        try:
            room.price_per_kwh = float(price_str) if price_str.strip() else room.price_per_kwh
        except ValueError:
            pass
        
        room.status = request.form.get('status', room.status)
        db.session.commit()
        flash('电表信息已更新', 'success')
        return redirect(url_for('admin.room_list'))
    return render_template('edit_room.html', room=room)

@bp.route('/room/<int:room_id>/change_meter', methods=['GET', 'POST'])
def change_meter(room_id):
    from models import MeterChange
    room = Room.query.get_or_404(room_id)
    if request.method == 'POST':
        # 处理旧表最后读数（可能为空）
        old_final_str = request.form.get('old_final_reading', '0')
        try:
            old_final = float(old_final_str) if old_final_str.strip() else 0.0
        except ValueError:
            old_final = 0.0
        
        # 处理新表初始底数（可能为空）
        new_initial_str = request.form.get('new_initial_reading', '0')
        try:
            new_initial = float(new_initial_str) if new_initial_str.strip() else 0.0
        except ValueError:
            new_initial = 0.0
        
        change_date = datetime.strptime(request.form.get('change_date'), '%Y-%m-%d').date()
        reason = request.form.get('reason', '')
        
        change = MeterChange(
            room_id=room_id,
            old_final_reading=old_final,
            new_initial_reading=new_initial,
            change_date=change_date,
            reason=reason
        )
        db.session.add(change)
        db.session.commit()
        
        from utils.calc import recalculate_from_date
        recalculate_from_date(room_id, change_date)
        
        flash('换表记录已保存，数据已重新计算', 'success')
        return redirect(url_for('room.detail', room_id=room_id))
    return render_template('change_meter.html', room=room)