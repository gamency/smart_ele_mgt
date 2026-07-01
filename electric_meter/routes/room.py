from flask import Blueprint, render_template, request, send_file
from models import db, Room, MeterReading, MeterPoint, DailyStat
from utils.calc import get_period_stats, get_readings_for_date, calculate_day_total
from utils.export import export_room_bill
from datetime import datetime, timedelta
import io

bp = Blueprint('room', __name__, url_prefix='/room')

@bp.route('/<int:room_id>')
def detail(room_id):
    room = Room.query.get_or_404(room_id)

    # 日期筛选
    period = request.args.get('period', 'month')
    today = datetime.now().date()

    if period == 'today':
        start = end = today
    elif period == 'week':
        start = today - timedelta(days=today.weekday())
        end = today
    elif period == 'month':
        start = today.replace(day=1)
        end = today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        start = last_month.replace(day=1)
        end = last_month
    else:
        start = datetime.strptime(request.args.get('start', today.strftime('%Y-%m-%d')), '%Y-%m-%d').date()
        end = datetime.strptime(request.args.get('end', today.strftime('%Y-%m-%d')), '%Y-%m-%d').date()

    stats = get_period_stats(room_id, start, end)

    # 环比
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)
    prev_stats = get_period_stats(room_id, prev_start, prev_end)

    change_pct = 0
    if prev_stats['total_kwh'] > 0:
        change_pct = round((stats['total_kwh'] - prev_stats['total_kwh']) / prev_stats['total_kwh'] * 100, 1)

    # 每日数据（用于图表和表格）
    daily_data = []
    cumulative_data = []
    interval_data = []
    current = start

    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    while current <= end:
        stat = DailyStat.query.filter_by(room_id=room_id, stat_date=current).first()
        readings = get_readings_for_date(room_id, current)

        day_info = {
            'date': current,
            'readings': readings,
            'total_kwh': stat.total_kwh if stat else 0,
            'total_cost': stat.total_cost if stat else 0,
            'status': stat.status if stat else 'missing',
            'estimation_note': stat.estimation_note if stat else ''
        }
        daily_data.append(day_info)

        # 累计数据（用于累计折线图）
        if stat:
            cumulative_data.append({
                'date': current.strftime('%m-%d'),
                'cumulative': stat.cumulative_kwh,
                'daily': stat.total_kwh
            })

        # 区间数据（用于时段柱状图）- 只取单日详细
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

    # 视图模式
    view = request.args.get('view', 'cumulative')

    return render_template('room_detail.html',
                         room=room,
                         stats=stats,
                         prev_stats=prev_stats,
                         change_pct=change_pct,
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

    readings_data = []
    current = start
    while current <= end:
        stat = DailyStat.query.filter_by(room_id=room_id, stat_date=current).first()
        readings = get_readings_for_date(room_id, current)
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
