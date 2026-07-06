from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import db, Room, DailyStat, PowerCompanyBill
from utils.calc import (
    get_building_stats, get_building_daily_totals_range, 
    get_floor_daily_totals, get_building_daily_total, get_period_stats,
    get_homepage_reconciliation,
    get_floor_period_stats  # ===== 新增导入 =====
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

    building_data = get_building_stats(start, end)

    total_cross = building_data['total_cross']
    total_system = building_data['total_system']
    total_exact = building_data['total_exact']
    total_estimated = building_data['total_estimated']

    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']

    # ===== 分类统计（完整版） =====
    rental_total_cross = 0
    shop_total_cross = 0
    public_total_cross = 0
    landlord_total_cross = 0

    for item in room_cross_list:
        rtype = item['room'].room_type
        if rtype == '分户出租':
            rental_total_cross += item['cross_kwh']
        elif rtype == '商铺':
            shop_total_cross += item['cross_kwh']
        elif rtype == '公共用电':
            public_total_cross += item['cross_kwh']
        elif rtype == '房东自住':
            landlord_total_cross += item['cross_kwh']

    rental_total_cross = round(rental_total_cross, 2)
    shop_total_cross = round(shop_total_cross, 2)
    public_total_cross = round(public_total_cross, 2)
    landlord_total_cross = round(landlord_total_cross, 2)

    tenant_total_cross = round(rental_total_cross + shop_total_cross, 2)
    landlord_all_total = round(public_total_cross + landlord_total_cross, 2)

    # 公共占比（基于租户+公共，不含房东自住，因为房东自住是房东自己的事）
    total_for_ratio = tenant_total_cross + public_total_cross
    public_ratio = (public_total_cross / total_for_ratio * 100) if total_for_ratio > 0 else 0

    # 公共用电总电费（用于表格合计）
    public_total_cost = sum(
        item['cross_kwh'] * item['room'].price_per_kwh 
        for item in room_cross_list if item['room'].room_type == '公共用电'
    )
    public_total_cost = round(public_total_cost, 2)

    # ===== 新增：公共用电总电费（用于表格合计） =====
    public_total_cost = sum(
        item['cross_kwh'] * item['room'].price_per_kwh 
        for item in room_cross_list if item['room'].room_type == '公共用电'
    )
    public_total_cost = round(public_total_cost, 2)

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
    recon = get_homepage_reconciliation(start, end)
    power_kwh = recon['power_kwh']

    diff = 0
    diff_pct = 0
    diff_status = 'normal'
    if power_kwh:
        diff = round(total_cross - power_kwh, 2)
        diff_pct = round(diff / power_kwh * 100, 2) if power_kwh else 0
        if diff < 0:
            diff_status = 'danger'
        elif diff_pct > 5:
            diff_status = 'warning'

    # 环比
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)

    prev_building_data = get_building_stats(prev_start, prev_end)
    prev_cross = prev_building_data['total_cross']
    prev_stats_map = prev_building_data['room_stats']

    total_change_pct = 0
    if prev_cross > 0:
        total_change_pct = round((total_cross - prev_cross) / prev_cross * 100, 1)

    # 异常预警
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

    # 楼层数据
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

    # 公共用电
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
                         recon=recon,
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
                         period=period,
                         # ===== 新增变量 =====
                         rental_total_cross=rental_total_cross,
                         public_total_cross=public_total_cross,
                         public_ratio=public_ratio,
                         public_total_cost=public_total_cost,
                         landlord_total_cross=landlord_total_cross,
                         tenant_total_cross=tenant_total_cross,
                         shop_total_cross=shop_total_cross)


@bp.route('/floor_stats')
def floor_stats():
    period = request.args.get('period', 'today')
    start, end = get_period_dates(period, request)
    today = datetime.now().date()

    # 获取楼层统计
    floor_totals = get_floor_period_stats(start, end)

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    building_data = get_building_stats(start, end)
    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']

    # ===== 重新设计分类统计 =====
    # 租户承担：分户出租 + 商铺
    rental_total = 0      # 分户出租
    shop_total = 0        # 商铺
    public_total = 0      # 公共用电
    landlord_total = 0    # 房东自住

    for item in room_cross_list:
        rtype = item['room'].room_type
        if rtype == '分户出租':
            rental_total += item['cross_kwh']
        elif rtype == '商铺':
            shop_total += item['cross_kwh']
        elif rtype == '公共用电':
            public_total += item['cross_kwh']
        elif rtype == '房东自住':
            landlord_total += item['cross_kwh']
        # 其他类型（如"其他"）可以归入"其他"或忽略

    rental_total = round(rental_total, 2)
    shop_total = round(shop_total, 2)
    public_total = round(public_total, 2)
    landlord_total = round(landlord_total, 2)

    # 租户承担合计 = 分户出租 + 商铺
    tenant_total = round(rental_total + shop_total, 2)

    # 房东承担合计 = 公共用电 + 房东自住
    landlord_all_total = round(public_total + landlord_total, 2)

    # 整栋总用电 = 租户承担 + 房东承担
    building_total = round(tenant_total + landlord_all_total, 2)

    # 用于饼图：租户承担（细分为出租和商铺）、公共用电、房东自住
    pie_labels = ['分户出租', '商铺', '公共用电', '房东自住']
    pie_values = [rental_total, shop_total, public_total, landlord_total]
    pie_colors = ['rgba(46, 204, 113, 0.8)', 'rgba(52, 152, 219, 0.8)', 
                  'rgba(243, 156, 18, 0.8)', 'rgba(155, 89, 182, 0.8)']

    # 楼层明细数据（保持不变）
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

    return render_template('floor_stats.html',
                         floors_data=floors_data,
                         today=today,
                         start=start,
                         end=end,
                         period=period,
                         # 分类统计
                         building_total=building_total,
                         tenant_total=tenant_total,
                         rental_total=rental_total,
                         shop_total=shop_total,
                         public_total=public_total,
                         landlord_total=landlord_total,
                         landlord_all_total=landlord_all_total,
                         pie_labels=pie_labels,
                         pie_values=pie_values,
                         pie_colors=pie_colors)
