from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from models import db, Room, DailyStat, PowerCompanyBill, TenancyRecord, RentBill, PaymentRecord, PublicExpense, RepairExpense, MeterReading, Meter
from utils.calc import (
    get_building_stats, get_building_daily_totals_range, 
    get_floor_daily_totals, get_building_daily_total, get_period_stats,
    get_homepage_reconciliation,
    get_floor_period_stats, get_cross_period_usage
)
from datetime import datetime, timedelta
from sqlalchemy import func, and_
from utils.display import display_floor, display_floor_short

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
    """综合首页"""
    today = datetime.now().date()
    
    # ===== 1. 时间选择器 =====
    period = request.args.get('period', 'month')
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    
    if period == 'today':
        start_date = today
        end_date = today
    elif period == 'week':
        start_date = today - timedelta(days=today.weekday())
        end_date = today
    elif period == 'month':
        start_date = today.replace(day=1)
        end_date = today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        start_date = last_month.replace(day=1)
        end_date = last_month
    elif period == 'half_year':
        start_date = today - timedelta(days=180)
        end_date = today
    elif period == 'year_to_date':
        start_date = today.replace(month=1, day=1)
        end_date = today
    elif period == 'custom' and start_str and end_str:
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
    else:
        start_date = today.replace(day=1)
        end_date = today
    
    # ===== 2. 统计卡片（按账单归属统计） =====
    bills = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_start <= end_date
    ).all()
    total_receivable = sum(b.total_amount for b in bills)
    bills_count = len(bills)

    # ===== 已收：统计当月账单对应的已收金额 =====
    total_received = 0
    for b in bills:
        # 通过查询获取付款记录（不使用 payment_records 属性）
        payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
        total_received += sum(p.amount for p in payments)
    total_received = round(total_received, 2)

    from routes.billing import get_external_bills
    external = get_external_bills(start_date, end_date)
    total_expense = external['total']

    # ===== 逾期：历史逾期总额（截止今天未结清账单） =====
    today = datetime.now().date()
    overdue_bills_list = RentBill.query.filter(
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).all()
    overdue_count = len(overdue_bills_list)
    overdue_total = 0
    for b in overdue_bills_list:
        payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
        paid = sum(p.amount for p in payments)
        overdue_total += (b.total_amount - paid)
    overdue_total = round(overdue_total, 2)
    
    net_income = total_received - total_expense
    
    # ===== 3. 水电统计（保持不变） =====
    total_electric_usage = 0
    electric_readings = MeterReading.query.filter(
        MeterReading.resource_type == 'electric',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()
    room_readings = {}
    for r in electric_readings:
        if r.room_id not in room_readings:
            room_readings[r.room_id] = []
        room_readings[r.room_id].append(r)
    for rid, readings in room_readings.items():
        if len(readings) >= 2:
            total_electric_usage += readings[-1].reading_value - readings[0].reading_value
    total_electric_usage = round(max(0, total_electric_usage), 2)
    
    total_water_usage = 0
    water_readings = MeterReading.query.filter(
        MeterReading.resource_type.in_(['cold_water', 'hot_water']),
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()
    room_water_readings = {}
    for r in water_readings:
        if r.room_id not in room_water_readings:
            room_water_readings[r.room_id] = []
        room_water_readings[r.room_id].append(r)
    for rid, readings in room_water_readings.items():
        if len(readings) >= 2:
            total_water_usage += readings[-1].reading_value - readings[0].reading_value
    total_water_usage = round(max(0, total_water_usage), 2)
    
    active_tenancies = TenancyRecord.query.filter(
        TenancyRecord.status == 'active',
        TenancyRecord.start_date <= today,
        (TenancyRecord.end_date.is_(None) | (TenancyRecord.end_date >= today))
    ).count()
    total_rooms = Room.query.filter_by(status='active').count()
    
    # ===== 水费统计（保持不变） =====
    from utils.config_utils import get_cold_water_price, get_hot_water_price
    from models import ExternalBill
    
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    total_water_cross = 0
    water_cold = 0
    water_hot = 0
    for room in Room.query.filter_by(status='active').all():
        cold_rdgs = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.resource_type == 'cold_water',
            MeterReading.reading_date >= start_date,
            MeterReading.reading_date <= end_date,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        hot_rdgs = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.resource_type == 'hot_water',
            MeterReading.reading_date >= start_date,
            MeterReading.reading_date <= end_date,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        cold_usage = 0
        hot_usage = 0
        if len(cold_rdgs) >= 2:
            cold_usage = cold_rdgs[-1].reading_value - cold_rdgs[0].reading_value
            cold_usage = max(0, cold_usage)
        if len(hot_rdgs) >= 2:
            hot_usage = hot_rdgs[-1].reading_value - hot_rdgs[0].reading_value
            hot_usage = max(0, hot_usage)
        water_cold += cold_usage
        water_hot += hot_usage
    total_water_cross = round(water_cold + water_hot, 2)
    
    total_water_cost = round((water_cold * cold_price) + (water_hot * hot_price), 2)
    
    water_bills = ExternalBill.query.filter(
        ExternalBill.resource_type == 'water',
        ExternalBill.period_start >= start_date,
        ExternalBill.period_start <= end_date
    ).all()
    water_bill_total = sum(b.total_usage or 0 for b in water_bills)
    water_diff = None
    water_diff_pct = 0
    if water_bill_total > 0:
        water_diff = round(total_water_cross - water_bill_total, 2)
        water_diff_pct = round(water_diff / water_bill_total * 100, 2)
    
    monthly_water = []
    for i in range(5, -1, -1):
        m_date = today - timedelta(days=30*i)
        m_start = m_date.replace(day=1)
        if m_date.month == 12:
            m_end = datetime(m_date.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            m_end = datetime(m_date.year, m_date.month + 1, 1).date() - timedelta(days=1)
        
        cold_rdgs = MeterReading.query.filter(
            MeterReading.resource_type == 'cold_water',
            MeterReading.reading_date >= m_start,
            MeterReading.reading_date <= m_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        hot_rdgs = MeterReading.query.filter(
            MeterReading.resource_type == 'hot_water',
            MeterReading.reading_date >= m_start,
            MeterReading.reading_date <= m_end,
            MeterReading.reading_value.isnot(None)
        ).order_by(MeterReading.reading_date.asc()).all()
        cold_total = 0
        hot_total = 0
        if len(cold_rdgs) >= 2:
            cold_total = cold_rdgs[-1].reading_value - cold_rdgs[0].reading_value
            cold_total = max(0, cold_total)
        if len(hot_rdgs) >= 2:
            hot_total = hot_rdgs[-1].reading_value - hot_rdgs[0].reading_value
            hot_total = max(0, hot_total)
        monthly_water.append({
            'month': m_start.strftime('%Y-%m'),
            'cold': round(cold_total, 2),
            'hot': round(hot_total, 2),
            'total': round(cold_total + hot_total, 2)
        })
    
    # ===== 电费统计（保持不变） =====
    start = start_date
    end = end_date
    
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    building_data = get_building_stats(start, end)
    total_cross = building_data['total_cross']
    total_system = building_data['total_system']
    total_exact = building_data['total_exact']
    total_estimated = building_data['total_estimated']
    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']
    
    rental_total_cross = 0
    shop_total_cross = 0
    public_total_cross = 0
    landlord_total_cross = 0
    public_total_cost = 0
    landlord_total_cost = 0
    for item in room_cross_list:
        cross_kwh = item['cross_kwh']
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
    
    # 上期数据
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
    
    def calc_change(current, prev):
        if prev == 0:
            return 0, 0, 'new'
        diff = round(current - prev, 2)
        pct = round(diff / prev * 100, 1)
        status = 'up' if diff > 0 else 'down' if diff < 0 else 'same'
        return diff, pct, status
    
    tenant_diff, tenant_pct, tenant_status = calc_change(tenant_total_cross, prev_tenant_total)
    public_diff, public_pct, public_status = calc_change(public_total_cross, prev_public_total)
    landlord_diff, landlord_pct, landlord_status = calc_change(landlord_total_cross, prev_landlord_total)
    landlord_all_diff, landlord_all_pct, landlord_all_status = calc_change(landlord_all_total, prev_landlord_all)
    
    public_alert = None
    if public_status == 'up' and public_pct > 10:
        public_alert = f'公共用电环比上升 {public_pct}%，建议排查：1) 是否有新增公共设备？2) 是否有设备老化？3) 是否存在偷电？'
    elif public_status == 'down' and public_pct > 10:
        public_alert = f'公共用电环比下降 {abs(public_pct)}%，可能是部分公共设备停用或节能措施见效。'
    
    room_stats_list = []
    for r in rooms:
        stat = room_stats_map.get(r.id, {
            'total_kwh': 0, 'exact_kwh': 0, 'estimated_kwh': 0,
            'total_cost': 0, 'cross_kwh': 0
        })
        room_stats_list.append({'room': r, 'stat': stat})
    
    total_cost = 0
    for item in room_cross_list:
        if item['cross_kwh'] is not None:
            total_cost += item['cross_kwh'] * item['room'].price_per_kwh
    total_cost = round(total_cost, 2)
    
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
    
    prev_cross = prev_building_data['total_cross']
    total_change_pct = 0
    if prev_cross is not None and prev_cross > 0 and total_cross is not None:
        total_change_pct = round((total_cross - prev_cross) / prev_cross * 100, 1)
    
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
    
    floor_totals = get_floor_daily_totals(today)
    floor_nums = [f for f in sorted(set(r.floor for r in rooms)) if f != 999] + [999] if 999 in set(r.floor for r in rooms) else []
    floors_data = []
    for floor in floor_nums:
        floor_rooms = [r for r in rooms if r.floor == floor]
        floors_data.append({
            'floor': floor,
            'total': floor_totals.get(floor, 0),
            'rooms': floor_rooms
        })
    
    thirty_days_ago = today - timedelta(days=29)
    daily_totals_map = get_building_daily_totals_range(thirty_days_ago, today)
    daily_labels = []
    daily_values = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        daily_labels.append(d.strftime('%m-%d'))
        daily_values.append(daily_totals_map.get(d, 0))
    
    public_rooms = [r for r in rooms if r.room_type == '公共用电']
    public_stats = []
    for r in public_rooms:
        stat = room_stats_map.get(r.id, {'cross_kwh': 0, 'total_cost': 0})
        if stat.get('cross_kwh') is None:
            stat['cross_kwh'] = 0
        public_stats.append({'room': r, 'stat': stat})
    
    floor_colors = {
        0: 'rgba(156, 39, 176, 0.8)',
        1: 'rgba(231, 76, 60, 0.8)',
        2: 'rgba(52, 152, 219, 0.8)',
        3: 'rgba(46, 204, 113, 0.8)',
        4: 'rgba(243, 156, 18, 0.8)',
        5: 'rgba(26, 188, 156, 0.8)',
        999: 'rgba(160, 160, 160, 0.8)',
    }
    usage_distribution = []
    for item in room_stats_list:
        r = item['room']
        cross_kwh = item['stat'].get('cross_kwh', 0)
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
    
    # ===== 渲染模板 =====
    return render_template('index.html',
        # 时间选择
        period=period,
        start=start,
        end=end,
        start_date=start_date,
        end_date=end_date,
        # 统计卡片（修改后）
        total_receivable=round(total_receivable, 2),
        total_received=round(total_received, 2),
        total_expense=round(total_expense, 2),
        net_income=round(net_income, 2),
        overdue_count=overdue_count,
        overdue_total=overdue_total,
        bills_count=bills_count,
        total_electric_usage=total_electric_usage,
        total_water_usage=total_water_usage,
        active_tenancies=active_tenancies,
        total_rooms=total_rooms,
        # 水费
        total_water_cross=total_water_cross,
        total_water_cost=total_water_cost,
        water_cold=round(water_cold, 2),
        water_hot=round(water_hot, 2),
        cold_price=cold_price,
        hot_price=hot_price,
        water_bill_total=round(water_bill_total, 2),
        water_diff=water_diff,
        water_diff_pct=water_diff_pct,
        monthly_water=monthly_water,
        # 原有电费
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
        prev_tenant_total=prev_tenant_total,
        prev_public_total=prev_public_total,
        prev_landlord_total=prev_landlord_total,
        prev_landlord_all=prev_landlord_all,
        prev_start=prev_start,
        prev_end=prev_end,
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
        now=datetime.now()
    )

@bp.route('/floor_stats')
def floor_stats():
    """楼层统计页面"""
    from utils.display import display_floor
    
    period = request.args.get('period', 'today')
    start, end = get_period_dates(period, request)
    today = datetime.now().date()

    floor_totals = get_floor_period_stats(start, end)

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    building_data = get_building_stats(start, end)
    room_stats_map = building_data['room_stats']
    room_cross_list = building_data['room_cross_list']

    # ===== 直接使用 building_data 的 total_system，不再被覆盖 =====
    building_total = building_data.get('total_system', 0)

    # 分类统计（用于展示租户承担、公共用电、房东自住）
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
    # ⭐ 关键修复：不再用 tenant_total + landlord_all_total 覆盖 building_total
    # building_total 保持使用 building_data.get('total_system', 0)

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

    floor_labels = [display_floor(f) for f in floor_nums]
    floor_values = [floor_totals.get(f, 0) for f in floor_nums]

    return render_template('floor_stats.html',
                         floors_data=floors_data,
                         today=today,
                         start=start,
                         end=end,
                         period=period,
                         building_total=building_total,      # ✅ 使用正确的值
                         tenant_total=tenant_total,
                         rental_total=rental_total,
                         shop_total=shop_total,
                         public_total=public_total,
                         landlord_total=landlord_total,
                         landlord_all_total=landlord_all_total,
                         pie_labels=pie_labels,
                         pie_values=pie_values,
                         pie_colors=pie_colors,
                         floor_labels=floor_labels,
                         floor_values=floor_values)

# ========== API：供电局对账相关（原有保留） ==========
# 以下所有 API 路由保持原有不变


@bp.route('/api/dashboard', methods=['GET'])
def api_dashboard():
    """安卓 App 首页卡片数据（含房东/租户分类）"""
    from datetime import datetime, timedelta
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
    
    room_cross_list = building_data.get('room_cross_list', [])
    rental_total = 0.0
    shop_total = 0.0
    public_total = 0.0
    landlord_total = 0.0
    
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
    
    tenant_total = round(rental_total + shop_total, 2)
    landlord_all_total = round(public_total + landlord_total, 2)
    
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
    from datetime import datetime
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
    """近N天日总用电趋势"""
    from datetime import datetime, timedelta
    from models import DailyStat
    from sqlalchemy import func
    
    days = request.args.get('days', 7, type=int)
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days - 1)
    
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