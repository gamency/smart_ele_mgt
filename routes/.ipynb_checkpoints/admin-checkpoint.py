# routes/admin.py（精简版）
from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, MeterChange
from datetime import datetime
from utils.calc import recalculate_from_date

bp = Blueprint('admin', __name__, url_prefix='/admin')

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
        room.meter_type = request.form.get('meter_type', 'mechanical')
        
        price_str = request.form.get('price_per_kwh', str(room.price_per_kwh))
        try:
            room.price_per_kwh = float(price_str) if price_str.strip() else room.price_per_kwh
        except ValueError:
            pass
        
        # 如果手动修改房间类型，联动更新 cost_owner
        if room.room_type in ['分户出租', '商铺出租']:
            room.cost_owner = 'tenant'
        elif room.room_type in ['房东自住', '商铺自营', '公共用电']:
            room.cost_owner = 'landlord'
        else:
            room.cost_owner = 'landlord'
        
        room.status = request.form.get('status', room.status)
        db.session.commit()
        flash('房间信息已更新', 'success')
        return redirect(url_for('admin.room_list'))
    return render_template('edit_room.html', room=room)

@bp.route('/room/<int:room_id>/change_meter', methods=['GET', 'POST'])
def change_meter(room_id):
    from models import MeterChange
    room = Room.query.get_or_404(room_id)
    if request.method == 'POST':
        old_final_str = request.form.get('old_final_reading', '0')
        new_initial_str = request.form.get('new_initial_reading', '0')
        try:
            old_final = float(old_final_str) if old_final_str.strip() else 0.0
        except ValueError:
            old_final = 0.0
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