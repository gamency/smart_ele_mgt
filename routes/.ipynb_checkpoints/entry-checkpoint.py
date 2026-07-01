from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, MeterReading, MeterPoint
from utils.calc import recalculate_from_date
from datetime import datetime

bp = Blueprint('entry', __name__, url_prefix='/entry')

@bp.route('/', methods=['GET', 'POST'])
def index():
    reading_date_str = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    reading_date = datetime.strptime(reading_date_str, '%Y-%m-%d').date()
    show_incomplete = request.args.get('incomplete', '0') == '1'
    
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()
    
    existing = {}
    readings = MeterReading.query.filter_by(reading_date=reading_date).all()
    for r in readings:
        existing[(r.room_id, r.point_id)] = r.reading_value
    
    room_status = {}
    for room in rooms:
        room_readings = {k[1]: v for k, v in existing.items() if k[0] == room.id}
        if len(room_readings) == 7:
            room_status[room.id] = 'complete'
        elif len(room_readings) > 0:
            room_status[room.id] = 'partial'
        else:
            room_status[room.id] = 'missing'
    
    if show_incomplete:
        rooms = [r for r in rooms if room_status[r.id] != 'complete']
    
    if request.method == 'POST':
        changed_rooms = set()
        for key, value in request.form.items():
            if key.startswith('reading_') and value.strip():
                parts = key.split('_')
                room_id = int(parts[1])
                point_id = int(parts[2])
                val = float(value)
                
                mr = MeterReading.query.filter_by(
                    room_id=room_id,
                    reading_date=reading_date,
                    point_id=point_id
                ).first()
                
                if mr:
                    if mr.reading_value != val:
                        mr.reading_value = val
                        mr.updated_at = datetime.now()
                        changed_rooms.add(room_id)
                else:
                    db.session.add(MeterReading(
                        room_id=room_id,
                        reading_date=reading_date,
                        point_id=point_id,
                        reading_value=val
                    ))
                    changed_rooms.add(room_id)
        
        db.session.commit()
        
        for room_id in changed_rooms:
            recalculate_from_date(room_id, reading_date)
        
        flash(f'已保存 {len(changed_rooms)} 个电表数据，自动计算完成', 'success')
        return redirect(url_for('entry.index', date=reading_date_str, incomplete=show_incomplete))
    
    return render_template('entry.html',
                         rooms=rooms,
                         points=points,
                         reading_date=reading_date,
                         existing=existing,
                         room_status=room_status,
                         show_incomplete=show_incomplete)