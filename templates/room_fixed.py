from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file
from models import db, Room, MeterReading, MeterPoint, DailyStat
from utils.calc import get_cross_period_usage, get_readings_for_date
from datetime import datetime, timedelta
import io
import csv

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
        start = datetime.strptime(request_obj.args.get('start', today.strftime('%Y-%m-%d')), '%Y-%m-%d').date()
        end = datetime.strptime(request_obj.args.get('end', today.strftime('%Y-%m-%d')), '%Y-%m-%d').date()
        return start, end


@bp.route('/<int:room_id>')
def detail(room_id):
    """房间用电详情 - 新版：以跨期实际用电为核心，去掉日总累计估算"""
    room = Room.query.get_or_404(room_id)
    period = request.args.get('period', 'month')
    view = request.args.get('view', 'cumulative')
    start, end = get_period_dates(period, request)

    # ===== 核心：跨期实际用电计算 =====
    cross_kwh, first_info, last_info, days_span = get_cross_period_usage(room_id, start, end)
    has_cross_data = cross_kwh > 0 and first_info is not None and last_info is not None

    # 抄表覆盖率统计
    all_days = (end - start).days + 1
    recorded_days = 0
    current = start
    while current <= end:
        readings = get_readings_for_date(room_id, current)
        if readings:
            recorded_days += 1
        current += timedelta(days=1)
    coverage_pct = round(recorded_days / all_days * 100, 1) if all_days > 0 else 0

    # ===== 环比计算（同样基于跨期）=====
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)
    prev_cross, prev_first, prev_last, prev_span = get_cross_period_usage(room_id, prev_start, prev_end)
    prev_has_cross = prev_cross > 0 and prev_first is not None

    change_pct = 0
    if prev_cross > 0 and has_cross_data:
        change_pct = round((cross_kwh - prev_cross) / prev_cross * 100, 1)

    # ===== 图表数据：只展示有实际读数的数据 =====
    cumulative_data = []
    current = start
    while current <= end:
        readings = get_readings_for_date(room_id, current)
        if readings:
            max_pt = max(readings.keys())
            cumulative_data.append({'date': current.strftime('%m-%d'), 'cumulative': readings[max_pt], 'point': MeterPoint.query.get(max_pt).point_name if max_pt else ''})
        current += timedelta(days=1)

    interval_data = []
    current = start
    while current <= end:
        readings = get_readings_for_date(room_id, current)
        if readings and len(readings) >= 2:
            points = sorted(readings.keys())
            for i in range(len(points) - 1):
                val = round(readings[points[i+1]] - readings[points[i]], 2)
                pt1 = MeterPoint.query.get(points[i])
                pt2 = MeterPoint.query.get(points[i+1])
                interval_data.append({'name': current.strftime('%m-%d') + ' ' + (pt1.point_name if pt1 else '') + '~' + (pt2.point_name if pt2 else ''), 'value': val, 'exact': True})
        current += timedelta(days=1)

    points_all = MeterPoint.query.order_by(MeterPoint.sort_order).all()
    daily_data = []
    prev_day_readings = None
    prev_day_date = None
    current = start
    while current <= end:
        readings = get_readings_for_date(room_id, current)
        if readings:
            day_readings = {}
            for pt in points_all:
                if pt.id in readings:
                    day_readings[pt.id] = readings[pt.id]
            status = 'complete' if len(readings) == 7 else 'partial'

            # 计算日总用电量：当天最后读数 - 前一天最后读数
            total_kwh = 0
            if prev_day_readings and prev_day_date:
                curr_max_pt = max(readings.keys())
                prev_max_pt = max(prev_day_readings.keys())
                days_gap = (current - prev_day_date).days
                if days_gap > 0:
                    total_kwh = round((readings[curr_max_pt] - prev_day_readings[prev_max_pt]) / days_gap, 2)

            daily_data.append({
                'date': current.strftime('%Y-%m-%d'),
                'readings': day_readings,
                'status': status,
                'has_reading': True,
                'total_kwh': total_kwh if total_kwh > 0 else 0
            })
            prev_day_readings = readings
            prev_day_date = current
        current += timedelta(days=1)

    daily_trend = []
    prev_val = None
    prev_date = None
    for day in daily_data:
        if day['readings']:
            max_pt = max(day['readings'].keys())
            curr_val = day['readings'][max_pt]
            if prev_val is not None and prev_date is not None:
                days_gap = (datetime.strptime(day['date'], '%Y-%m-%d').date() - prev_date).days
                if days_gap > 0:
                    daily_kwh = round((curr_val - prev_val) / days_gap, 2)
                    daily_trend.append({'date': day['date'], 'total_kwh': daily_kwh, 'has_reading': True})
            prev_val = curr_val
            prev_date = datetime.strptime(day['date'], '%Y-%m-%d').date()

    stats = {'cross_kwh': cross_kwh, 'total_kwh': cross_kwh}

    return render_template('room_detail.html',
        room=room, stats=stats, has_cross_data=has_cross_data,
        first_info=first_info, last_info=last_info, days_span=days_span,
        coverage_pct=coverage_pct, total_days=all_days, recorded_days=recorded_days,
        prev_cross=prev_cross, prev_has_cross=prev_has_cross, change_pct=change_pct,
        cumulative_data=cumulative_data, interval_data=interval_data,
        daily_data=daily_data if view != 'daily' else daily_trend,
        view=view, start=start, end=end, period=period)


@bp.route('/<int:room_id>/export')
def export_bill(room_id):
    """导出Excel账单 - 基于跨期实际用电"""
    room = Room.query.get_or_404(room_id)
    start = datetime.strptime(request.args.get('start'), '%Y-%m-%d').date()
    end = datetime.strptime(request.args.get('end'), '%Y-%m-%d').date()
    cross_kwh, first_info, last_info, days_span = get_cross_period_usage(room_id, start, end)
    total_cost = round(cross_kwh * room.price_per_kwh, 2)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['房间', '楼层', '类型', '电价', '起始日期', '起始读数', '结束日期', '结束读数', '跨期用电(度)', '电费(元)'])
    writer.writerow([room.name, room.floor, room.room_type, room.price_per_kwh,
        first_info['date'] if first_info else '', first_info['value'] if first_info else '',
        last_info['date'] if last_info else '', last_info['value'] if last_info else '',
        cross_kwh, total_cost])
    output.seek(0)
    return send_file(io.BytesIO(output.getvalue().encode('utf-8-sig')), mimetype='text/csv',
        as_attachment=True, download_name=f'{room.name}_{start}_{end}_账单.csv')
