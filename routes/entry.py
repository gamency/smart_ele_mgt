# routes/entry.py
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from models import db, Room, MeterReading, MeterPoint, DailyStat
from datetime import datetime, timedelta
from utils.calc import recalculate_from_date
from utils.wiki_sync import sync_usage_page, sync_room_page, sync_index_page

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

    # 只查询电表读数
    existing_readings = MeterReading.query.filter(
        MeterReading.reading_date == reading_date,
        MeterReading.resource_type == 'electric'
    ).all()
    existing_map = {(r.room_id, r.point_id): r.reading_value for r in existing_readings}

    prev_date = reading_date - timedelta(days=1)
    prev_readings = MeterReading.query.filter(
        MeterReading.reading_date == prev_date,
        MeterReading.resource_type == 'electric'
    ).all()
    prev_map = {(r.room_id, r.point_id): r.reading_value for r in prev_readings}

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

    return render_template('entry.html',
                         rooms=rooms,
                         points=points,
                         reading_date=reading_date,
                         existing_map=existing_map,
                         prev_map=prev_map,
                         room_status=room_status,
                         show_incomplete=show_incomplete)


@bp.route('/save', methods=['POST'])
def save_readings():
    """保存抄表数据 + 自动复制 24:00 到次日 00:00"""
    reading_date = datetime.strptime(request.form.get('reading_date'), '%Y-%m-%d').date()
    user = session.get('username', 'system')

    # 收集所有提交的读数
    submitted_readings = []
    room_ids_updated = set()

    for key, value in request.form.items():
        if not key.startswith('reading_'):
            continue

        parts = key.split('_')
        if len(parts) != 3:
            continue

        try:
            room_id = int(parts[1])
            point_id = int(parts[2])
        except ValueError:
            continue

        value_str = value.strip()
        if not value_str:
            continue

        try:
            reading_value = float(value_str)
        except ValueError:
            continue

        if reading_value < 0:
            flash(f'房间 {room_id} 读数不能为负数，请重新输入', 'danger')
            return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))

        submitted_readings.append({
            'room_id': room_id,
            'point_id': point_id,
            'value': reading_value
        })
        room_ids_updated.add(room_id)

        # 保存或更新当前读数
        existing = MeterReading.query.filter_by(
            room_id=room_id,
            point_id=point_id,
            reading_date=reading_date
        ).first()

        if existing:
            existing.reading_value = reading_value
            existing.updated_at = datetime.now()
            existing.updated_by = user
            if existing.resource_type is None or existing.resource_type == 'unknown':
                existing.resource_type = 'electric'
        else:
            new_reading = MeterReading(
                room_id=room_id,
                point_id=point_id,
                reading_date=reading_date,
                reading_value=reading_value,
                updated_by=user,
                resource_type='electric',
                source='manual',
                confirmed=True
            )
            db.session.add(new_reading)

    # 自动复制：24:00 → 次日 00:00
    POINT_24 = 7
    POINT_00 = 1
    next_date = reading_date + timedelta(days=1)

    for item in submitted_readings:
        if item['point_id'] == POINT_24:
            existing_next = MeterReading.query.filter_by(
                room_id=item['room_id'],
                point_id=POINT_00,
                reading_date=next_date
            ).first()

            if existing_next:
                if existing_next.reading_value == 0 or existing_next.reading_value is None:
                    existing_next.reading_value = item['value']
                    existing_next.updated_at = datetime.now()
                    existing_next.updated_by = user + '(自动复制)'
                    if existing_next.resource_type is None or existing_next.resource_type == 'unknown':
                        existing_next.resource_type = 'electric'
            else:
                new_reading = MeterReading(
                    room_id=item['room_id'],
                    point_id=POINT_00,
                    reading_date=next_date,
                    reading_value=item['value'],
                    updated_by=user + '(自动复制)',
                    resource_type='electric',
                    source='auto_copy',
                    confirmed=True
                )
                db.session.add(new_reading)

    db.session.commit()

    # 重新计算所有房间的 DailyStat
    rooms = Room.query.filter_by(status='active').all()
    for room in rooms:
        recalculate_from_date(room.id, reading_date)

    session.pop('confirmed_high_value', None)

    # ===== Wiki 同步 =====
    try:
        for rid in room_ids_updated:
            sync_room_page(rid)
            sync_usage_page(rid, reading_date.strftime('%Y-%m'))
        sync_index_page()
    except Exception as e:
        print(f"Wiki sync error: {e}")

    flash(f'{reading_date} 抄表数据已保存并重新计算，知识库已同步', 'success')
    return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))


@bp.route('/copy_prev', methods=['POST'])
def copy_prev():
    """一键复制前一天的读数到当天"""
    reading_date = datetime.strptime(request.form.get('date'), '%Y-%m-%d').date()
    prev_date = reading_date - timedelta(days=1)
    user = session.get('username', 'system')

    # 只复制电表读数
    prev_readings = MeterReading.query.filter(
        MeterReading.reading_date == prev_date,
        MeterReading.resource_type == 'electric'
    ).all()
    if not prev_readings:
        flash('前一天没有电表数据，无法复制', 'warning')
        return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))

    count = 0
    room_ids_copied = set()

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
                updated_by=user + '(复制)',
                resource_type='electric',
                source='copy',
                confirmed=True
            )
            db.session.add(new_reading)
            room_ids_copied.add(r.room_id)
            count += 1

    db.session.commit()

    rooms = Room.query.filter_by(status='active').all()
    for room in rooms:
        recalculate_from_date(room.id, reading_date)

    # ===== Wiki 同步 =====
    try:
        for rid in room_ids_copied:
            sync_room_page(rid)
            sync_usage_page(rid, reading_date.strftime('%Y-%m'))
        sync_index_page()
    except Exception as e:
        print(f"Wiki sync error: {e}")

    flash(f'成功从 {prev_date} 复制 {count} 条读数到 {reading_date}，知识库已同步', 'success')
    return redirect(url_for('entry.index', date=reading_date.strftime('%Y-%m-%d')))