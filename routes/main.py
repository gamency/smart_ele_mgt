from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, DailyStat, PowerCompanyBill
from utils.calc import (
    get_building_stats, get_building_daily_totals_range, 
    get_floor_daily_totals, get_building_daily_total, get_period_stats
)
from datetime import datetime, timedelta

bp = Blueprint('main', __name__)


def get_period_dates(period, request_obj=None):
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
            (request_obj or request).args.get('start', today.strftime('%Y-%m-%d')), 
            '%Y-%m-%d'
        ).date()
        end = datetime.strptime(
            (request_obj or request).args.get('end', today.strftime('%Y-%m-%d')), 
            '%Y-%m-%d'
        ).date()
        return start, end


@bp.route('/')
def index():
    period = request.args.get('period', 'month')
    start, end = get_period_dates(period)
    today = datetime.now().date()

    # 获取所有房间（1次查询）
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    room_ids = [r.id for r in rooms]

    # ==================== 核心：get_building_stats 现在返回两个不同的值 ====================
    building_data = get_building_stats(start, end)

    # 跨期实际用电（真实抄表走字）
    total_cross = building_data['total_cross']
    # 周期总用电（日总累计参考，含估算）
    total_system = building_data['total_system']
    total_exact = building_data['total_exact']
    total_estimated = building_data['total_estimated']

    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']

    # 组装 room_stats_list（模板需要 room 对象）
    room_stats_list = []
    for r in rooms:
        stat = room_stats_map.get(r.id, {
            'total_kwh': 0, 'exact_kwh': 0, 'estimated_kwh': 0,
            'total_cost': 0, 'cross_kwh': 0
        })
        room_stats_list.append({'room': r, 'stat': stat})

    # 周期总电费 = 各户跨期 × 各户电价
    total_cost = sum(
        item['cross_kwh'] * item['room'].price_per_kwh 
        for item in room_cross_list
    )
    total_cost = round(total_cost, 2)

    # 供电局对账
    bill = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start <= start,
        PowerCompanyBill.period_end >= end
    ).first()

    diff = 0
    diff_pct = 0
    diff_status = 'normal'
    if bill:
        diff = round(total_cross - bill.total_kwh, 2)
        diff_pct = round(diff / bill.total_kwh * 100, 2) if bill.total_kwh else 0
        if diff < 0:
            diff_status = 'danger'
        elif diff_pct > 5:
            diff_status = 'warning'

    # 环比（用跨期实际用电）
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)

    # 环比也用批量查询
    prev_building_data = get_building_stats(prev_start, prev_end)
    prev_cross = prev_building_data['total_cross']
    prev_stats_map = prev_building_data['room_stats']

    total_change_pct = 0
    if prev_cross > 0:
        total_change_pct = round((total_cross - prev_cross) / prev_cross * 100, 1)

    # 异常预警（复用已有数据，不重新查询）
    alerts = []
    for item in room_stats_list:
        r = item['room']
        if r.room_type in ('公共用电', '房东自住'):
            continue

        curr_cross = item['stat']['cross_kwh']
        prev_cross_room = prev_stats_map.get(r.id, {}).get('cross_kwh', 0)

        if prev_cross_room > 0 and curr_cross > 0:
            change = (curr_cross - prev_cross_room) / prev_cross_room * 100
            if change > 30:
                alerts.append({
                    'room': r,
                    'change': round(change, 1),
                    'curr': curr_cross,
                    'prev': prev_cross_room
                })

    # 楼层数据 - 1次查询获取所有楼层
    floor_totals = get_floor_daily_totals(today)
    floor_nums = sorted(set(r.floor for r in rooms))
    floors_data = []
    for floor in floor_nums:
        floor_rooms = [r for r in rooms if r.floor == floor]
        floors_data.append({
            'floor': floor,
            'total': floor_totals.get(floor, 0),
            'rooms': floor_rooms
        })

    # 每日总量 - 1次查询获取30天
    thirty_days_ago = today - timedelta(days=29)
    daily_totals_map = get_building_daily_totals_range(thirty_days_ago, today)

    daily_labels = []
    daily_values = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        daily_labels.append(d.strftime('%m-%d'))
        daily_values.append(daily_totals_map.get(d, 0))

    # 公共用电（复用已有数据）
    public_rooms = [r for r in rooms if r.room_type == '公共用电']
    public_stats = []
    for r in public_rooms:
        stat = room_stats_map.get(r.id, {
            'cross_kwh': 0, 'total_cost': 0
        })
        public_stats.append({'room': r, 'stat': stat})

    # 用电分布数据
    floor_colors = {
        0: 'rgba(156, 39, 176, 0.8)',
        1: 'rgba(231, 76, 60, 0.8)',
        2: 'rgba(52, 152, 219, 0.8)',
        3: 'rgba(46, 204, 113, 0.8)',
        4: 'rgba(243, 156, 18, 0.8)',
        5: 'rgba(26, 188, 156, 0.8)',
        6: 'rgba(255, 87, 34, 0.8)',
    }

    usage_distribution = []
    for item in room_stats_list:
        r = item['room']
        usage_distribution.append({
            'name': r.name,
            'floor': r.floor,
            'floor_label': '公共' if r.floor == 0 else f'{r.floor}层',
            'type': r.room_type,
            'cross_kwh': item['stat']['cross_kwh'],
            'color': floor_colors.get(r.floor, 'rgba(150, 150, 150, 0.7)')
        })

    return render_template('index.html',
                         rooms=rooms,
                         room_stats=room_stats_list,
                         total_system=total_system,
                         total_exact=total_exact,
                         total_estimated=total_estimated,
                         total_cost=total_cost,
                         total_cross=total_cross,
                         room_cross_list=room_cross_list,
                         total_change_pct=total_change_pct,
                         bill=bill,
                         diff=diff,
                         diff_pct=diff_pct,
                         diff_status=diff_status,
                         alerts=alerts,
                         floors_data=floors_data,
                         daily_labels=daily_labels,
                         daily_values=daily_values,
                         public_stats=public_stats,
                         usage_distribution=usage_distribution,
                         start=start,
                         end=end,
                         period=period)


@bp.route('/floor_stats')
def floor_stats():
    today = datetime.now().date()
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    # 1次查询获取所有楼层今日数据
    floor_totals = get_floor_daily_totals(today)

    # 1次查询获取所有房间今日统计
    today_stats = get_building_stats(today, today)
    room_stats_map = today_stats['room_stats']

    floor_nums = sorted(set(r.floor for r in rooms))
    floors_data = []
    for floor in floor_nums:
        floor_rooms = [r for r in rooms if r.floor == floor]
        room_details = []
        for r in floor_rooms:
            stat = room_stats_map.get(r.id, {'total_kwh': 0, 'cross_kwh': 0})
            room_details.append({'room': r, 'stat': stat})
        floors_data.append({
            'floor': floor,
            'total': floor_totals.get(floor, 0),
            'rooms': room_details
        })

    total_today = get_building_daily_total(today)

    return render_template('floor_stats.html',
                         floors_data=floors_data,
                         total_today=total_today,
                         today=today)


@bp.route('/bill_input', methods=['GET', 'POST'])
def bill_input():
    if request.method == 'POST':
        period_start = datetime.strptime(request.form.get('period_start'), '%Y-%m-%d').date()
        period_end = datetime.strptime(request.form.get('period_end'), '%Y-%m-%d').date()
        total_kwh = float(request.form.get('total_kwh', 0))
        note = request.form.get('note', '')

        bill = PowerCompanyBill(
            period_start=period_start,
            period_end=period_end,
            total_kwh=total_kwh,
            note=note
        )
        db.session.add(bill)
        db.session.commit()
        flash('供电局账单已录入', 'success')
        return redirect(url_for('main.index'))

    return render_template('bill_input.html')
