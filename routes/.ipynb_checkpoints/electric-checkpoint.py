# routes/electric.py
from flask import Blueprint, render_template, request
from models import db, Room, DailyStat, MeterReading
from datetime import datetime, timedelta
from sqlalchemy import func
from utils.calc import (
    get_building_stats, get_building_daily_totals_range,
    get_homepage_reconciliation
)
from utils.display import display_floor  # 确保顶部已导入


bp = Blueprint('electric', __name__, url_prefix='/electric')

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
    """电费管理概览页面"""
    today = datetime.now().date()
    period = request.args.get('period', 'month')
    start, end = get_period_dates(period)

    # ===== 获取房间数据 =====
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    room_ids = [r.id for r in rooms]

    # ===== 建筑统计数据 =====
    building_data = get_building_stats(start, end)
    total_cross = building_data.get('total_cross')
    total_cost = 0
    for item in building_data.get('room_cross_list', []):
        if item.get('cross_kwh') is not None:
            total_cost += item['cross_kwh'] * item['room'].price_per_kwh
    total_cost = round(total_cost, 2)

    # ===== 分类统计 =====
    room_cross_list = building_data.get('room_cross_list', [])
    rental_total_cross = 0
    shop_total_cross = 0
    public_total_cross = 0
    landlord_total_cross = 0
    public_total_cost = 0
    landlord_total_cost = 0

    for item in room_cross_list:
        cross_kwh = item.get('cross_kwh')
        if cross_kwh is None:
            continue
        rtype = item['room'].room_type
        price = item['room'].price_per_kwh
        if rtype == '分户出租':
            rental_total_cross += cross_kwh
        elif rtype == '商铺':
            shop_total_cross += cross_kwh
        elif rtype == '公共用电':
            public_total_cross += cross_kwh
            public_total_cost += cross_kwh * price
        elif rtype == '房东自住':
            landlord_total_cross += cross_kwh
            landlord_total_cost += cross_kwh * price

    tenant_total_cross = rental_total_cross + shop_total_cross
    landlord_all_total = public_total_cross + landlord_total_cross
    landlord_all_cost = public_total_cost + landlord_total_cost

    # ===== 上期数据 =====
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)
    prev_data = get_building_stats(prev_start, prev_end)
    prev_room_cross_list = prev_data.get('room_cross_list', [])

    prev_tenant = 0
    prev_public = 0
    prev_landlord = 0
    prev_landlord_all = 0
    for item in prev_room_cross_list:
        cross = item.get('cross_kwh')
        if cross is None:
            continue
        rtype = item['room'].room_type
        if rtype in ('分户出租', '商铺'):
            prev_tenant += cross
        elif rtype == '公共用电':
            prev_public += cross
        elif rtype == '房东自住':
            prev_landlord += cross
    prev_landlord_all = prev_public + prev_landlord

    def calc_change(current, prev):
        if prev == 0:
            return 0, 0, 'new'
        diff = round(current - prev, 2)
        pct = round(diff / prev * 100, 1)
        return diff, pct, 'up' if diff > 0 else 'down' if diff < 0 else 'same'

    tenant_diff, tenant_pct, tenant_status = calc_change(tenant_total_cross, prev_tenant)
    public_diff, public_pct, public_status = calc_change(public_total_cross, prev_public)
    landlord_diff, landlord_pct, landlord_status = calc_change(landlord_total_cross, prev_landlord)
    landlord_all_diff, landlord_all_pct, landlord_all_status = calc_change(landlord_all_total, prev_landlord_all)

    # ===== 公共用电告警 =====
    public_alert = None
    if public_status == 'up' and public_pct > 10:
        public_alert = f'公共用电环比上升 {public_pct}%，建议排查：1) 是否有新增公共设备？2) 是否有设备老化？3) 是否存在偷电？'
    elif public_status == 'down' and public_pct > 10:
        public_alert = f'公共用电环比下降 {abs(public_pct)}%，可能是部分公共设备停用或节能措施见效。'

    # ===== 供电局对账 =====
    recon = get_homepage_reconciliation(start, end)
    diff = None
    diff_pct = 0
    diff_status = 'normal'
    if recon.get('power_kwh') and total_cross is not None:
        diff = round(total_cross - recon['power_kwh'], 2)
        diff_pct = round(diff / recon['power_kwh'] * 100, 2) if recon['power_kwh'] else 0
        if diff < 0:
            diff_status = 'danger'
        elif diff_pct > 5:
            diff_status = 'warning'

    # ===== 每日趋势 =====
    thirty_days_ago = today - timedelta(days=29)
    daily_totals_map = get_building_daily_totals_range(thirty_days_ago, today)
    daily_labels = []
    daily_values = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        daily_labels.append(d.strftime('%m-%d'))
        daily_values.append(daily_totals_map.get(d, 0))

    # ===== 用电分布数据 =====
    floor_colors = {
        0: 'rgba(156, 39, 176, 0.8)',
        1: 'rgba(231, 76, 60, 0.8)',
        2: 'rgba(52, 152, 219, 0.8)',
        3: 'rgba(46, 204, 113, 0.8)',
        4: 'rgba(243, 156, 18, 0.8)',
        5: 'rgba(26, 188, 156, 0.8)',
        6: 'rgba(255, 87, 34, 0.8)',
        999: 'rgba(160, 160, 160, 0.8)',
    }
    usage_distribution = []
    room_stats_map = building_data.get('room_stats', {})
    for r in rooms:
        cross_kwh = room_stats_map.get(r.id, {}).get('cross_kwh', 0)
        if cross_kwh is None:
            cross_kwh = 0
        usage_distribution.append({
            'name': r.name,
            'floor': r.floor,
            'floor_label': display_floor(r.floor), 
            'type': r.room_type,
            'cross_kwh': cross_kwh,
            'color': floor_colors.get(r.floor, 'rgba(150, 150, 150, 0.7)')
        })

    # ===== 公共用电列表 =====
    public_stats = []
    for r in rooms:
        if r.room_type == '公共用电':
            stat = room_stats_map.get(r.id, {'cross_kwh': 0})
            public_stats.append({'room': r, 'stat': stat})

    # ===== 异常预警 =====
    alerts = []
    for r in rooms:
        if r.room_type in ('公共用电', '房东自住'):
            continue
        curr = room_stats_map.get(r.id, {}).get('cross_kwh', 0)
        if curr is None:
            continue
        prev_curr = prev_data.get('room_stats', {}).get(r.id, {}).get('cross_kwh', 0)
        if prev_curr is None:
            prev_curr = 0
        if prev_curr > 0 and curr > 0:
            change = (curr - prev_curr) / prev_curr * 100
            if change > 30:
                alerts.append({'room': r, 'change': round(change, 1), 'curr': curr, 'prev': prev_curr})

    return render_template('electric/index.html',
        now=datetime.now(),
        start=start,
        end=end,
        period=period,
        prev_start=prev_start,
        prev_end=prev_end,
        rooms=rooms,
        total_cross=total_cross,
        total_cost=total_cost,
        recon=recon,
        diff=diff,
        diff_pct=diff_pct,
        diff_status=diff_status,
        tenant_total_cross=tenant_total_cross,
        rental_total_cross=rental_total_cross,
        shop_total_cross=shop_total_cross,
        public_total_cross=public_total_cross,
        landlord_total_cross=landlord_total_cross,
        landlord_all_total=landlord_all_total,
        public_total_cost=public_total_cost,
        landlord_total_cost=landlord_total_cost,
        landlord_all_cost=landlord_all_cost,
        prev_tenant_total=prev_tenant,
        prev_public_total=prev_public,
        prev_landlord_total=prev_landlord,
        prev_landlord_all=prev_landlord_all,
        tenant_diff=tenant_diff,
        tenant_pct=tenant_pct,
        tenant_status=tenant_status,
        public_diff=public_diff,
        public_pct=public_pct,
        public_status=public_status,
        landlord_diff=landlord_diff,
        landlord_pct=landlord_pct,
        landlord_status=landlord_status,
        landlord_all_diff=landlord_all_diff,
        landlord_all_pct=landlord_all_pct,
        landlord_all_status=landlord_all_status,
        public_alert=public_alert,
        usage_distribution=usage_distribution,
        daily_labels=daily_labels,
        daily_values=daily_values,
        public_stats=public_stats,
        room_cross_list=room_cross_list,
        alerts=alerts,
    )