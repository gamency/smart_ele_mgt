from flask import Blueprint, render_template, request, redirect, url_for, flash,jsonify
from models import db, Room, DailyStat, PowerCompanyBill
from utils.calc import (
    get_building_stats, get_building_daily_totals_range, 
    get_floor_daily_totals, get_building_daily_total, get_period_stats,
    get_homepage_reconciliation,
    get_floor_period_stats
)
from datetime import datetime, timedelta
from sqlalchemy import func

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

    # 获取所有房间
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    room_ids = [r.id for r in rooms]

    building_data = get_building_stats(start, end)

    total_cross = building_data['total_cross']  # 可能是 None
    total_system = building_data['total_system']
    total_exact = building_data['total_exact']
    total_estimated = building_data['total_estimated']

    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']

    # ===== 分类统计（本期）- 处理 None =====
    rental_total_cross = 0
    shop_total_cross = 0
    public_total_cross = 0
    landlord_total_cross = 0
    public_total_cost = 0
    landlord_total_cost = 0
    landlord_all_cost = 0
    has_valid_cross = False

    for item in room_cross_list:
        cross_kwh = item['cross_kwh']
        # 跳过 None 值
        if cross_kwh is None:
            continue
        
        has_valid_cross = True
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

    rental_total_cross = round(rental_total_cross, 2)
    shop_total_cross = round(shop_total_cross, 2)
    public_total_cross = round(public_total_cross, 2)
    landlord_total_cross = round(landlord_total_cross, 2)

    tenant_total_cross = round(rental_total_cross + shop_total_cross, 2)
    landlord_all_total = round(public_total_cross + landlord_total_cross, 2)

    public_total_cost = round(public_total_cost, 2)
    landlord_total_cost = round(landlord_total_cost, 2)
    landlord_all_cost = round(public_total_cost + landlord_total_cost, 2)

    total_all = tenant_total_cross + landlord_all_total
    public_ratio = (public_total_cross / total_all * 100) if total_all > 0 else 0

    # ===== 计算上期数据（环比） =====
    prev_period_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=prev_period_days - 1)

    prev_building_data = get_building_stats(prev_start, prev_end)
    prev_room_cross_list = prev_building_data['room_cross_list']

    prev_rental_total = 0
    prev_shop_total = 0
    prev_public_total = 0
    prev_landlord_total = 0

    for item in prev_room_cross_list:
        cross_kwh = item['cross_kwh']
        if cross_kwh is None:
            continue
        rtype = item['room'].room_type
        if rtype == '分户出租':
            prev_rental_total += cross_kwh
        elif rtype == '商铺':
            prev_shop_total += cross_kwh
        elif rtype == '公共用电':
            prev_public_total += cross_kwh
        elif rtype == '房东自住':
            prev_landlord_total += cross_kwh

    prev_rental_total = round(prev_rental_total, 2)
    prev_shop_total = round(prev_shop_total, 2)
    prev_public_total = round(prev_public_total, 2)
    prev_landlord_total = round(prev_landlord_total, 2)
    prev_tenant_total = round(prev_rental_total + prev_shop_total, 2)
    prev_landlord_all = round(prev_public_total + prev_landlord_total, 2)

    # 辅助函数：计算变化
    def calc_change(current, prev):
        if prev == 0:
            return 0, 0, 'new'
        diff = round(current - prev, 2)
        pct = round(diff / prev * 100, 1)
        status = 'up' if diff > 0 else 'down' if diff < 0 else 'same'
        return diff, pct, status

    # 各项环比
    tenant_diff, tenant_pct, tenant_status = calc_change(tenant_total_cross, prev_tenant_total)
    public_diff, public_pct, public_status = calc_change(public_total_cross, prev_public_total)
    landlord_diff, landlord_pct, landlord_status = calc_change(landlord_total_cross, prev_landlord_total)
    landlord_all_diff, landlord_all_pct, landlord_all_status = calc_change(landlord_all_total, prev_landlord_all)

    # 公共用电异常提示
    public_alert = None
    if public_status == 'up' and public_pct > 10:
        public_alert = f'公共用电环比上升 {public_pct}%，建议排查：1) 是否有新增公共设备？2) 是否有设备老化？3) 是否存在偷电？'
    elif public_status == 'down' and public_pct > 10:
        public_alert = f'公共用电环比下降 {abs(public_pct)}%，可能是部分公共设备停用或节能措施见效。'

    # 组装 room_stats_list
    room_stats_list = []
    for r in rooms:
        stat = room_stats_map.get(r.id, {
            'total_kwh': 0, 'exact_kwh': 0, 'estimated_kwh': 0,
            'total_cost': 0, 'cross_kwh': 0
        })
        room_stats_list.append({'room': r, 'stat': stat})

    # 周期总电费（所有房间）- 跳过 None
    total_cost = 0
    for item in room_cross_list:
        if item['cross_kwh'] is not None:
            total_cost += item['cross_kwh'] * item['room'].price_per_kwh
    total_cost = round(total_cost, 2)

    # 供电局对账
    recon = get_homepage_reconciliation(start, end)
    power_kwh = recon['power_kwh']

    diff = 0
    diff_pct = 0
    diff_status = 'normal'

    if power_kwh is not None:
        if total_cross is None:
            diff = None
            diff_pct = None
            diff_status = 'no_data'
        else:
            diff = round(total_cross - power_kwh, 2)
            diff_pct = round(diff / power_kwh * 100, 2) if power_kwh else 0
            if diff < 0:
                diff_status = 'danger'
            elif diff_pct > 5:
                diff_status = 'warning'

    # 环比（整栋跨期）- 处理 None
    prev_cross = prev_building_data['total_cross']
    total_change_pct = 0
    if prev_cross is not None and prev_cross > 0 and total_cross is not None:
        total_change_pct = round((total_cross - prev_cross) / prev_cross * 100, 1)

    # 异常预警
    alerts = []
    for item in room_stats_list:
        r = item['room']
        if r.room_type in ('公共用电', '房东自住'):
            continue

        curr_cross = item['stat'].get('cross_kwh', 0)
        if curr_cross is None:
            continue
        prev_cross_room = prev_building_data['room_stats'].get(r.id, {}).get('cross_kwh', 0)
        if prev_cross_room is None:
            prev_cross_room = 0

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

    # 每日总量
    thirty_days_ago = today - timedelta(days=29)
    daily_totals_map = get_building_daily_totals_range(thirty_days_ago, today)

    daily_labels = []
    daily_values = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        daily_labels.append(d.strftime('%m-%d'))
        daily_values.append(daily_totals_map.get(d, 0))

    # 公共用电明细
    public_rooms = [r for r in rooms if r.room_type == '公共用电']
    public_stats = []
    for r in public_rooms:
        stat = room_stats_map.get(r.id, {
            'cross_kwh': 0, 'total_cost': 0
        })
        # 将 None 转换为 0
        if stat.get('cross_kwh') is None:
            stat['cross_kwh'] = 0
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
    print("daily_values:", daily_values)
    for item in room_stats_list:
        r = item['room']
        cross_kwh = item['stat'].get('cross_kwh', 0)
        if cross_kwh is None:
            cross_kwh = 0
        usage_distribution.append({
            'name': r.name,
            'floor': r.floor,
            'floor_label': '公共' if r.floor == 0 else f'{r.floor}层',
            'type': r.room_type,
            'cross_kwh': cross_kwh,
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
                         # 分类统计
                         tenant_total_cross=tenant_total_cross,
                         rental_total_cross=rental_total_cross,
                         shop_total_cross=shop_total_cross,
                         public_total_cross=public_total_cross,
                         landlord_total_cross=landlord_total_cross,
                         landlord_all_total=landlord_all_total,
                         public_ratio=public_ratio,
                         public_total_cost=public_total_cost,
                         landlord_total_cost=landlord_total_cost,
                         landlord_all_cost=landlord_all_cost,
                         # 上期数据
                         prev_tenant_total=prev_tenant_total,
                         prev_public_total=prev_public_total,
                         prev_landlord_total=prev_landlord_total,
                         prev_landlord_all=prev_landlord_all,
                         prev_start=prev_start,
                         prev_end=prev_end,
                         # 环比变化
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
                         public_alert=public_alert)


@bp.route('/floor_stats')
def floor_stats():
    period = request.args.get('period', 'today')
    start, end = get_period_dates(period, request)
    today = datetime.now().date()

    floor_totals = get_floor_period_stats(start, end)

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    building_data = get_building_stats(start, end)
    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']

    # 分类统计（用于饼图）- 处理 None
    rental_total = 0
    shop_total = 0
    public_total = 0
    landlord_total = 0

    for item in room_cross_list:
        cross_kwh = item['cross_kwh']
        if cross_kwh is None:
            continue
        rtype = item['room'].room_type
        if rtype == '分户出租':
            rental_total += cross_kwh
        elif rtype == '商铺':
            shop_total += cross_kwh
        elif rtype == '公共用电':
            public_total += cross_kwh
        elif rtype == '房东自住':
            landlord_total += cross_kwh

    rental_total = round(rental_total, 2)
    shop_total = round(shop_total, 2)
    public_total = round(public_total, 2)
    landlord_total = round(landlord_total, 2)

    tenant_total = round(rental_total + shop_total, 2)
    landlord_all_total = round(public_total + landlord_total, 2)
    building_total = round(tenant_total + landlord_all_total, 2)

    pie_labels = ['分户出租', '商铺', '公共用电', '房东自住']
    pie_values = [rental_total, shop_total, public_total, landlord_total]
    pie_colors = ['rgba(46, 204, 113, 0.8)', 'rgba(52, 152, 219, 0.8)', 
                  'rgba(243, 156, 18, 0.8)', 'rgba(155, 89, 182, 0.8)']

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

# 添加这个 API 接口，供安卓 App 调用
@bp.route('/api/dashboard', methods=['GET'])
def api_dashboard():
    """安卓 App 首页卡片数据（含房东/租户分类）"""
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    
    if start_str and end_str:
        start = datetime.strptime(start_str, '%Y-%m-%d').date()
        end = datetime.strptime(end_str, '%Y-%m-%d').date()
    else:
        today = datetime.now().date()
        start = today.replace(day=1)
        end = today
    
    building_data = get_building_stats(start, end)
    recon = get_homepage_reconciliation(start, end)
    
    total_cross = building_data.get('total_cross', 0)
    if total_cross is None:
        total_cross = 0
    
    # 计算各分类用电
    room_cross_list = building_data.get('room_cross_list', [])
    rental_total = 0.0   # 分户出租
    shop_total = 0.0     # 商铺
    public_total = 0.0   # 公共用电
    landlord_total = 0.0 # 房东自住
    
    for item in room_cross_list:
        cross = item.get('cross_kwh')
        if cross is None or cross <= 0:
            continue
        room = item['room']
        if room.room_type == '分户出租':
            rental_total += cross
        elif room.room_type == '商铺':
            shop_total += cross
        elif room.room_type == '公共用电':
            public_total += cross
        elif room.room_type == '房东自住':
            landlord_total += cross
    
    tenant_total = round(rental_total + shop_total, 2)      # 租户承担
    landlord_all_total = round(public_total + landlord_total, 2)  # 房东承担
    
    # 计算环比变化（同上月对比）
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=(end - start).days)
    prev_data = get_building_stats(prev_start, prev_end)
    prev_room_cross_list = prev_data.get('room_cross_list', [])
    
    prev_tenant = 0.0
    prev_landlord = 0.0
    for item in prev_room_cross_list:
        cross = item.get('cross_kwh')
        if cross is None or cross <= 0:
            continue
        room = item['room']
        if room.room_type in ('分户出租', '商铺'):
            prev_tenant += cross
        elif room.room_type in ('公共用电', '房东自住'):
            prev_landlord += cross
    
    def calc_change(current, prev):
        if prev == 0:
            return 0, 0, 'new'
        diff = round(current - prev, 2)
        pct = round(diff / prev * 100, 1)
        return diff, pct, 'up' if diff > 0 else 'down' if diff < 0 else 'same'
    
    tenant_diff, tenant_pct, tenant_status = calc_change(tenant_total, prev_tenant)
    landlord_diff, landlord_pct, landlord_status = calc_change(landlord_all_total, prev_landlord)
    
    # 总电费
    total_cost = 0
    for item in room_cross_list:
        cross = item.get('cross_kwh')
        if cross is not None and cross > 0:
            total_cost += cross * item['room'].price_per_kwh
    
    return jsonify({
        'total_cross': round(total_cross, 2),
        'total_cost': round(total_cost, 2),
        'power_kwh': recon.get('power_kwh'),
        'diff': round(total_cross - recon.get('power_kwh', 0), 2) if recon.get('power_kwh') else None,
        'diff_pct': round((total_cross - recon.get('power_kwh', 0)) / recon.get('power_kwh', 1) * 100, 2) if recon.get('power_kwh') and recon.get('power_kwh') > 0 else 0,
        'landlord_cost': landlord_all_total,
        'landlord_diff': landlord_diff,
        'landlord_pct': landlord_pct,
        'landlord_status': landlord_status,
        'tenant_cost': tenant_total,
        'tenant_diff': tenant_diff,
        'tenant_pct': tenant_pct,
        'tenant_status': tenant_status,
        'period_start': start.strftime('%Y-%m-%d'),
        'period_end': end.strftime('%Y-%m-%d')
    })

@bp.route('/api/rooms_usage', methods=['GET'])
def api_rooms_usage():
    """返回所有活跃房间的跨期用电数据"""
    
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    
    if start_str and end_str:
        start = datetime.strptime(start_str, '%Y-%m-%d').date()
        end = datetime.strptime(end_str, '%Y-%m-%d').date()
    else:
        today = datetime.now().date()
        start = today.replace(day=1)
        end = today
    
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    result = []
    for room in rooms:
        stats = get_period_stats(room.id, start, end)
        cross_kwh = stats.get('cross_kwh', 0)
        if cross_kwh is None:
            cross_kwh = 0
        result.append({
            'id': room.id,
            'name': room.name,
            'floor': room.floor,
            'room_type': room.room_type,
            'total_kwh': round(cross_kwh, 2),
            'price': room.price_per_kwh
        })
    return jsonify(result)

@bp.route('/api/daily_trend', methods=['GET'])
def api_daily_trend():
    """近7天日总用电趋势"""
    days = request.args.get('days', 7, type=int)
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days - 1)
    
    # 从 daily_stats 查询每日整栋总用电
    results = db.session.query(
        DailyStat.stat_date,
        func.coalesce(func.sum(DailyStat.total_kwh), 0).label('total')
    ).filter(
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).group_by(DailyStat.stat_date).order_by(DailyStat.stat_date).all()
    
    data = []
    for r in results:
        data.append({
            'date': r.stat_date.strftime('%Y-%m-%d'),
            'total': round(float(r.total), 2)
        })
    return jsonify(data)