from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, MeterReading, MeterPoint
from utils.calc import recalculate_from_date
from datetime import datetime, timedelta

bp = Blueprint('entry', __name__, url_prefix='/entry')

@bp.route('/', methods=['GET', 'POST'])
def index():
    reading_date_str = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    reading_date = datetime.strptime(reading_date_str, '%Y-%m-%d').date()
    show_incomplete = request.args.get('incomplete', '0') == '1'

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    # 加载已有数据
    existing = {}
    readings = MeterReading.query.filter_by(reading_date=reading_date).all()
    for r in readings:
        existing[(r.room_id, r.point_id)] = r.reading_value

    # 计算各房间状态
    room_status = {}
    for room in rooms:
        room_readings = {k[1]: v for k, v in existing.items() if k[0] == room.id}
        if len(room_readings) == 7:
            room_status[room.id] = 'complete'
        elif len(room_readings) > 0:
            room_status[room.id] = 'partial'
        else:
            room_status[room.id] = 'missing'

    # 筛选
    if show_incomplete:
        rooms = [r for r in rooms if room_status[r.id] != 'complete']

    if request.method == 'POST':
        changed_rooms = set()
        sync_logs = []  # 记录同步日志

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

                # ==================== 24:00 ↔ 00:00 自动同步 ====================
                sync_result = sync_24_00(room_id, reading_date, point_id, val)
                if sync_result:
                    sync_logs.append(sync_result)
                    changed_rooms.add(room_id)  # 同步也触发重新计算
                # =============================================================

        db.session.commit()

        # 自动重算（包括同步影响的日期）
        recalc_dates = set()
        for room_id in changed_rooms:
            recalculate_from_date(room_id, reading_date)
            recalc_dates.add(reading_date)

            # 如果同步了相邻日期，也需要重算
            sync_result = None
            for log in sync_logs:
                if log['room_id'] == room_id:
                    sync_date = log.get('sync_date')
                    if sync_date and sync_date != reading_date:
                        recalculate_from_date(room_id, sync_date)
                        recalc_dates.add(sync_date)

        # 构建提示消息
        msg = f'已保存 {len(changed_rooms)} 个电表数据'
        if sync_logs:
            msg += f'，自动同步 {len(sync_logs)} 条 24:00↔00:00 数据'
        msg += '，自动计算完成'

        flash(msg, 'success')
        return redirect(url_for('entry.index', date=reading_date_str, incomplete=show_incomplete))

    return render_template('entry.html',
                         rooms=rooms,
                         points=points,
                         reading_date=reading_date,
                         existing=existing,
                         room_status=room_status,
                         show_incomplete=show_incomplete)


def sync_24_00(room_id, reading_date, point_id, value):
    """
    24:00 ↔ 00:00 自动同步

    业务逻辑：
    - 今天的 24:00 = 明天的 00:00（同一个物理时刻）
    - 录入 24:00 时自动同步到明天的 00:00
    - 录入 00:00 时自动同步到昨天的 24:00

    返回：同步日志字典，如果没有同步则返回 None
    """

    # 情况1：录入的是 24:00 (point_id=7) → 同步到明天的 00:00 (point_id=1)
    if point_id == 7:
        next_date = reading_date + timedelta(days=1)
        existing = MeterReading.query.filter_by(
            room_id=room_id,
            reading_date=next_date,
            point_id=1
        ).first()

        if existing:
            if existing.reading_value != value:
                existing.reading_value = value
                existing.updated_at = datetime.now()
                existing.updated_by = 'auto_sync(24→00)'
                return {
                    'room_id': room_id,
                    'from': f'{reading_date} 24:00',
                    'to': f'{next_date} 00:00',
                    'value': value,
                    'action': 'update',
                    'sync_date': next_date
                }
        else:
            db.session.add(MeterReading(
                room_id=room_id,
                reading_date=next_date,
                point_id=1,
                reading_value=value,
                updated_by='auto_sync(24→00)'
            ))
            return {
                'room_id': room_id,
                'from': f'{reading_date} 24:00',
                'to': f'{next_date} 00:00',
                'value': value,
                'action': 'create',
                'sync_date': next_date
            }

    # 情况2：录入的是 00:00 (point_id=1) → 同步到昨天的 24:00 (point_id=7)
    elif point_id == 1:
        prev_date = reading_date - timedelta(days=1)
        existing = MeterReading.query.filter_by(
            room_id=room_id,
            reading_date=prev_date,
            point_id=7
        ).first()

        if existing:
            if existing.reading_value != value:
                existing.reading_value = value
                existing.updated_at = datetime.now()
                existing.updated_by = 'auto_sync(00→24)'
                return {
                    'room_id': room_id,
                    'from': f'{reading_date} 00:00',
                    'to': f'{prev_date} 24:00',
                    'value': value,
                    'action': 'update',
                    'sync_date': prev_date
                }
        else:
            db.session.add(MeterReading(
                room_id=room_id,
                reading_date=prev_date,
                point_id=7,
                reading_value=value,
                updated_by='auto_sync(00→24)'
            ))
            return {
                'room_id': room_id,
                'from': f'{reading_date} 00:00',
                'to': f'{prev_date} 24:00',
                'value': value,
                'action': 'create',
                'sync_date': prev_date
            }

    return None
