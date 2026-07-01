from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, DailyStat, PowerCompanyBill
from utils.calc import get_period_stats, get_building_daily_total, get_floor_daily_total
from datetime import datetime, timedelta

bp = Blueprint('main', __name__)

@bp.route('/')
def index():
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

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    # 整栋合计
    total_system = 0
    total_exact = 0
    total_estimated = 0
    total_cost = 0
    room_stats_list = []

    for r in rooms:
        stat = get_period_stats(r.id, start, end)
        total_system += stat['total_kwh']
        total_exact += stat['exact_kwh']
        total_estimated += stat['estimated_kwh']
        total_cost += stat['total_cost']
        room_stats_list.append({'room': r, 'stat': stat})

    total_system = round(total_system, 2)
    total_exact = round(total_exact, 2)
    total_estimated = round(total_estimated, 2)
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
        diff = round(total_system - bill.total_kwh, 2)
        diff_pct = round(diff / bill.total_kwh * 100, 2) if bill.total_kwh else 0
        if diff < 0:
            diff_status = 'danger'
        elif diff_pct > 5:
            diff_status = 'warning'

    # 环比
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)

    prev_total = 0
    for r in rooms:
        ps = get_period_stats(r.id, prev_start, prev_end)
        prev_total += ps['total_kwh']

    total_change_pct = 0
    if prev_total > 0:
        total_change_pct = round((total_system - prev_total) / prev_total * 100, 1)

    # 异常预警（环比突增>30%的分户）
    alerts = []
    for item in room_stats_list:
        r = item['room']
        if r.room_type in ('公共用电', '房东自住'):
            continue
        prev = get_period_stats(r.id, prev_start, prev_end)
        if prev['total_kwh'] > 0:
            change = (item['stat']['total_kwh'] - prev['total_kwh']) / prev['total_kwh'] * 100
            if change > 30:
                alerts.append({
                    'room': r,
                    'change': round(change, 1),
                    'curr': item['stat']['total_kwh'],
                    'prev': prev['total_kwh']
                })

    # 楼层数据（当日）
    floors_data = []
    floor_nums = sorted(set(r.floor for r in rooms))
    for floor in floor_nums:
        floor_rooms = [r for r in rooms if r.floor == floor]
        floor_total = get_floor_daily_total(floor, today)
        floors_data.append({
            'floor': floor if floor > 0 else '公共',
            'total': floor_total,
            'rooms': floor_rooms
        })

    # 每日总量数据（近30天）
    daily_labels = []
    daily_values = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        daily_labels.append(d.strftime('%m-%d'))
        daily_values.append(get_building_daily_total(d))

    # 公共用电汇总
    public_rooms = [r for r in rooms if r.room_type == '公共用电']
    public_stats = []
    for r in public_rooms:
        ps = get_period_stats(r.id, start, end)
        public_stats.append({'room': r, 'stat': ps})

    return render_template('index.html',
                         rooms=rooms,
                         room_stats=room_stats_list,
                         total_system=total_system,
                         total_exact=total_exact,
                         total_estimated=total_estimated,
                         total_cost=total_cost,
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
            'floor': floor if floor > 0 else '公共',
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
