from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from models import db, Room, MeterReading, MeterPoint, DailyStat
from datetime import datetime, timedelta
from utils.calc import recalculate_from_date

bp = Blueprint('entry', __name__, url_prefix='/entry')


@bp.route('/')
def index():
    """抄表录入主页面"""
    today = datetime.now().date()
    reading_date = request.args.get('date')
    if reading_date:
        reading_date = datetime.strptime(reading_date, '%Y-%m-%d').date()
    else:
        reading_date = today

    show_incomplete = request.args.get('incomplete') == '1'

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    # 当前日期的已有读数
    existing_readings = MeterReading.query.filter_by(reading_date=reading_date).all()
    existing_map = {(r.room_id, r.point_id): r.reading_value for r in existing_readings}

    # 前一天的读数（参考）
    prev_date = reading_date - timedelta(days=1)
    prev_readings = MeterReading.query.filter_by(reading_date=prev_date).all()
    prev_map = {(r.room_id, r.point_id): r.reading_value for r in prev_readings}

    # 计算每个房间的状态
    room_status = {}
    for room in rooms:
        has_any = False
        all_seven = True
        for pt in points:
            key = (room.id, pt.id)
            if key in existing_map:
                has_any = True
            else:
                all_seven = False
        if has_any and all_seven:
            room_status[room.id] = 'complete'
        elif has_any:
            room_status[room.id] = 'partial'
        else:
            room_status[room.id] = 'missing'

    if show_incomplete:
        rooms = [r for r in rooms if room_status.get(r.id) != 'complete']

    # 计算前一天日期用于显示（避免模板中使用 timedelta）
    prev_date_display = prev_date.strftime('%m-%d')

    return render_template('entry.html',
                         rooms=rooms,
                         points=points,
                         reading_date=reading_date,
                         existing_map=existing_map,
                         prev_map=prev_map,
                         room_status=room_status,
                         show_incomplete=show_incomplete,
                         prev_date_display=prev_date_display)  # 新增


@bp.route('/save', methods=['POST'])
def save_readings():
    """保存抄表数据"""
    reading_date = datetime.strptime(request.form.get('reading_date'), '%Y-%m-%d').date()
    user = session.get('username', 'system')

    # 收集所有提交的读数
    for key, value in request.form.items():
        if key.startswith('reading_'):
            # 格式必须是 reading_{room_id}_{point_id}
            parts = key.split('_')
            if len(parts) != 3:
                continue  # 忽略格式不对的字段（如 reading_date）
            try:
                room_id = int(parts[1])
                point_id = int(parts[2])
            except ValueError:
                continue  # 忽略非数字ID

            value_str = value.strip()
            if not value_str:
                continue

            try:
                reading_value = float(value_str)
            except ValueError:
                continue

            # 查找或创建记录
            existing = MeterReading.query.filter_by(
                room_id=room_id,
                point_id=point_id,
                reading_date=reading_date
            ).first()

            if existing:
                existing.reading_value = reading_value
                existing.updated_at = datetime.now()
                existing.updated_by = user
            else:
                new_reading = MeterReading(
                    room_id=room_id,
                    point_id=point_id,
                    reading_date=reading_date,
                    reading_value=reading_value,
                    updated_by=user
                )
                db.session.add(new_reading)

    db.session.commit()

    # 重新计算该日所有房间的 DailyStat
    rooms = Room.query.filter_by(status='active').all()
    for room in rooms:
        recalculate_from_date(room.id, reading_date)

    flash(f'{reading_date} 抄表数据已保存并重新计算', 'success')
    return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))


@bp.route('/copy_prev', methods=['POST'])
def copy_prev():
    """一键复制前一天的读数到当天"""
    date_str = request.form.get('date')
    if not date_str:
        flash('缺少日期参数', 'danger')
        return redirect(url_for('entry.index'))
    reading_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    prev_date = reading_date - timedelta(days=1)
    user = session.get('username', 'system')

    prev_readings = MeterReading.query.filter_by(reading_date=prev_date).all()
    if not prev_readings:
        flash('前一天没有数据，无法复制', 'warning')
        return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))

    count = 0
    for r in prev_readings:
        existing = MeterReading.query.filter_by(
            room_id=r.room_id,
            point_id=r.point_id,
            reading_date=reading_date
        ).first()
        if not existing:
            new_reading = MeterReading(
                room_id=r.room_id,
                point_id=r.point_id,
                reading_date=reading_date,
                reading_value=r.reading_value,
                updated_by=user + '(复制)'
            )
            db.session.add(new_reading)
            count += 1

    db.session.commit()

    # 重新计算
    rooms = Room.query.filter_by(status='active').all()
    for room in rooms:
        recalculate_from_date(room.id, reading_date)

    flash(f'成功从 {prev_date} 复制 {count} 条读数到 {reading_date}', 'success')
    return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))