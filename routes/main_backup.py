from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, DailyStat, PowerCompanyBill
from utils.calc import get_period_stats, get_building_daily_total, get_floor_daily_total, get_building_cross_usage
from datetime import datetime, timedelta

bp = Blueprint('main', __name__)

@bp.route('/')
def index():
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

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    # 整栋跨期实际用电（核心）
    total_cross, room_cross_list = get_building_cross_usage(start, end)

    # 日总累计（仅作参考）
    total_system = 0
    total_exact = 0
    total_estimated = 0
    room_stats_list = []

    for r in rooms:
        stat = get_period_stats(r.id, start, end)
        total_system += stat['total_kwh']
        total_exact += stat['exact_kwh']
        total_estimated += stat['estimated_kwh']
        room_stats_list.append({'room': r, 'stat': stat})

    total_system = round(total_system, 2)
    total_exact = round(total_exact, 2)
    total_estimated = round(total_estimated, 2)

    # 周期总电费 = 跨期实际用电 × 默认电价（或各户加权）
    total_cost = 0
    for item in room_cross_list:
        total_cost += item['cross_kwh'] * item['room'].price_per_kwh
    total_cost = round(total_cost, 2)

    # 供电局对账（用跨期实际用电对比）
    bill = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start <= start,
        PowerCompanyBill.period_end >= end
    ).first()

    diff = 0
    diff_pct = 0
    diff_status = 'normal'
    if bill:
        diff = round(total_cross - bill.total_kwh, 2)  # 跨期 - 供电局
        diff_pct = round(diff / bill.total_kwh * 100, 2) if bill.total_kwh else 0
        if diff < 0:
            diff_status = 'danger'
        elif diff_pct > 5:
            diff_status = 'warning'

    # 环比（用跨期实际用电）
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)

    prev_cross, _ = get_building_cross_usage(prev_start, prev_end)
    total_change_pct = 0
    if prev_cross > 0:
        total_change_pct = round((total_cross - prev_cross) / prev_cross * 100, 1)

    # 异常预警（用跨期用电）
    alerts = []
    for item in room_stats_list:
        r = item['room']
        if r.room_type in ('公共用电', '房东自住'):
            continue
        prev_stat = get_period_stats(r.id, prev_start, prev_end)
        if prev_stat['cross_kwh'] > 0:
            change = (item['stat']['cross_kwh'] - prev_stat['cross_kwh']) / prev_stat['cross_kwh'] * 100
            if change > 30:
                alerts.append({
                    'room': r,
                    'change': round(change, 1),
                    'curr': item['stat']['cross_kwh'],
                    'prev': prev_stat['cross_kwh']
                })

    # 楼层数据
    floors_data = []
    floor_nums = sorted(set(r.floor for r in rooms))
    for floor in floor_nums:
        floor_rooms = [r for r in rooms if r.floor == floor]
        floor_total = get_floor_daily_total(floor, today)
        floors_data.append({
            'floor': floor,
            'total': floor_total,
            'rooms': floor_rooms
        })

    # 每日总量
    daily_labels = []
    daily_values = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        daily_labels.append(d.strftime('%m-%d'))
        daily_values.append(get_building_daily_total(d))

    # 公共用电（用跨期）
    public_rooms = [r for r in rooms if r.room_type == '公共用电']
    public_stats = []
    for r in public_rooms:
        ps = get_period_stats(r.id, start, end)
        public_stats.append({'room': r, 'stat': ps})

    # 用电分布数据：所有电表，按楼层分色
    # 楼层颜色映射
    floor_colors = {
        0: 'rgba(156, 39, 176, 0.8)',   # 公共 - 紫色
        1: 'rgba(231, 76, 60, 0.8)',    # 1层 - 红
        2: 'rgba(52, 152, 219, 0.8)',   # 2层 - 蓝
        3: 'rgba(46, 204, 113, 0.8)',   # 3层 - 绿
        4: 'rgba(243, 156, 18, 0.8)',   # 4层 - 橙
        5: 'rgba(26, 188, 156, 0.8)',   # 5层 - 青
        6: 'rgba(255, 87, 34, 0.8)',    # 6层 - 深橙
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

    floors_data = []
    floor_nums = sorted(set(r.floor for r in rooms))

    for floor in floor_nums:
        floor_rooms = [r for r in rooms if r.floor == floor]
        floor_total = get_floor_daily_total(floor, today)
        room_details = []
        for r in floor_rooms:
            stat = get_period_stats(r.id, today, today)
            room_details.append({'room': r, 'stat': stat})
        floors_data.append({
            'floor': floor,
            'total': floor_total,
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
