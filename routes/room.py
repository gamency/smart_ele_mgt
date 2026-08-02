from flask import Blueprint, render_template, request, send_file
from models import db, Room, MeterReading, MeterPoint, DailyStat
from utils.calc import get_period_stats, get_readings_for_date, get_cross_period_usage
from utils.export import export_room_bill
from datetime import datetime, timedelta
from sqlalchemy import func
import io

bp = Blueprint('room', __name__, url_prefix='/room')


def get_period_dates(period, request_obj):
    """统一处理周期参数"""
    today = datetime.now().date()

    if period == 'today':
        return today, today
    elif period == 'week':
        return today - timedelta(days=today.weekday()), today
    elif period == 'month':
        return today.replace(day=1), today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        return last_month.replace(day=1), last_month
    else:
        start = datetime.strptime(
            request_obj.args.get('start', today.strftime('%Y-%m-%d')), 
            '%Y-%m-%d'
        ).date()
        end = datetime.strptime(
            request_obj.args.get('end', today.strftime('%Y-%m-%d')), 
            '%Y-%m-%d'
        ).date()
        return start, end


@bp.route('/<int:room_id>')
def detail(room_id):
    room = Room.query.get_or_404(room_id)
    all_rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()  # 新增

    period = request.args.get('period', 'month')
    start, end = get_period_dates(period, request)
    today = datetime.now().date()

    stats = get_period_stats(room_id, start, end)

    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)
    prev_stats = get_period_stats(room_id, prev_start, prev_end)

    change_pct = 0
    if prev_stats['total_kwh'] > 0:
        change_pct = round((stats['total_kwh'] - prev_stats['total_kwh']) / prev_stats['total_kwh'] * 100, 1)

    # 替换原来的 get_cross_period_usage_fast
    cross_kwh, first_info, last_info, days_span = get_cross_period_usage(room_id, start, end, resource_type='electric')
    # 如果 cross_kwh 为 None，表示区间内无有效读数
    if cross_kwh is None:
        cross_kwh = 0
    # 在模板中通过 cross_kwh_is_none 标记

    # 差异提示（修正 None 比较）
    cross_diff_warning = False
    cross_kwh_val = stats.get('cross_kwh')
    total_kwh_val = stats.get('total_kwh')
    if cross_kwh_val is not None and cross_kwh_val > 0 and total_kwh_val is not None and total_kwh_val > 0:
        diff_ratio = abs(cross_kwh_val - total_kwh_val) / cross_kwh_val * 100
        cross_diff_warning = diff_ratio > 20

    all_stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date >= start,
        DailyStat.stat_date <= end
    ).all()
    stat_map = {s.stat_date: s for s in all_stats}

    all_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date >= start,
        MeterReading.resource_type == 'electric',  # ← 只查电表
        MeterReading.reading_date <= end
    ).all()
    readings_map = {}
    for r in all_readings:
        if r.reading_date not in readings_map:
            readings_map[r.reading_date] = {}
        readings_map[r.reading_date][r.point_id] = r.reading_value

    daily_data = []
    cumulative_data = []
    interval_data = []
    current = start

    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    while current <= end:
        stat = stat_map.get(current)
        readings = readings_map.get(current, {})

        day_info = {
            'date': current,
            'readings': readings,
            'total_kwh': stat.total_kwh if stat and stat.status != 'missing' else None,
            'total_cost': stat.total_cost if stat and stat.status != 'missing' else None,
            'status': stat.status if stat else 'missing',
            'estimation_note': stat.estimation_note if stat else ''
        }
        daily_data.append(day_info)

        if stat and stat.status != 'missing':
            cumulative_data.append({
                'date': current.strftime('%m-%d'),
                'cumulative': stat.cumulative_kwh,
                'daily': stat.total_kwh
            })

        if current == today or len(daily_data) <= 7:
            intervals = []
            from utils.calc import POINT_SEQUENCE
            for start_pid, end_pid, name in POINT_SEQUENCE:
                if start_pid in readings and end_pid in readings:
                    val = round(readings[end_pid] - readings[start_pid], 2)
                    intervals.append({'name': name, 'value': val, 'exact': True})
                else:
                    intervals.append({'name': name, 'value': 0, 'exact': False})
            interval_data = intervals

        current += timedelta(days=1)

    view = request.args.get('view', 'daily')

    return render_template('room_detail.html',
                         room=room,
                         all_rooms=all_rooms,  # 新增
                         stats=stats,
                         prev_stats=prev_stats,
                         change_pct=change_pct,
                         cross_kwh=cross_kwh,
                         first_info=first_info,
                         last_info=last_info,
                         days_span=days_span,
                         cross_diff_warning=cross_diff_warning,
                         start=start,
                         end=end,
                         period=period,
                         daily_data=daily_data,
                         cumulative_data=cumulative_data,
                         interval_data=interval_data,
                         points=points,
                         view=view)


@bp.route('/<int:room_id>/export')
def export_bill(room_id):
    room = Room.query.get_or_404(room_id)
    start = datetime.strptime(request.args.get('start'), '%Y-%m-%d').date()
    end = datetime.strptime(request.args.get('end'), '%Y-%m-%d').date()

    stats = get_period_stats(room_id, start, end)

    all_stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date >= start,
        DailyStat.stat_date <= end
    ).all()
    stat_map = {s.stat_date: s for s in all_stats}

    all_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'electric',  # ← 只查电表
        MeterReading.reading_date >= start,
        MeterReading.reading_date <= end
    ).all()
    readings_map = {}
    for r in all_readings:
        if r.reading_date not in readings_map:
            readings_map[r.reading_date] = {}
        readings_map[r.reading_date][r.point_id] = r.reading_value

    readings_data = []
    current = start
    while current <= end:
        stat = stat_map.get(current)
        readings = readings_map.get(current, {})
        readings_data.append({
            'date': current,
            'readings': readings,
            'total_kwh': stat.total_kwh if stat else 0,
            'total_cost': stat.total_cost if stat else 0,
            'status': stat.status if stat else 'missing'
        })
        current += timedelta(days=1)

    wb = export_room_bill(room, stats, start, end, readings_data)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f'{room.name}_{start}_至_{end}_用电账单.xlsx'
    )


@bp.route('/api/recalculate/<int:room_id>', methods=['POST'])
def recalculate(room_id):
    from utils.calc import recalculate_from_date
    from_date = request.json.get('from_date')
    recalculate_from_date(room_id, datetime.strptime(from_date, '%Y-%m-%d').date())
    return {'status': 'ok'}