# routes/billing.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash, session
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading, Meter, PublicExpense, RepairExpense, PowerCompanyBill, ExternalBill, DailyStat
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
import calendar
from utils.config_utils import get_cold_water_price, get_hot_water_price
from utils.wiki_sync import sync_bill_page, sync_room_page, sync_index_page

bp = Blueprint('billing', __name__, url_prefix='/billing')


# ========== 日期辅助 ==========

def get_period_range(period_type, start_str=None, end_str=None):
    """根据快捷按钮类型计算时间范围"""
    today = datetime.now().date()
    
    if period_type == 'today':
        return today, today
    elif period_type == 'week':
        return today - timedelta(days=today.weekday()), today
    elif period_type == 'month':
        return today.replace(day=1), today
    elif period_type == 'last_month':
        first = today.replace(day=1)
        start = (first - timedelta(days=1)).replace(day=1)
        end = first - timedelta(days=1)
        return start, end
    elif period_type == 'half_year':
        return today - timedelta(days=180), today
    elif period_type == 'year_to_date':
        return today.replace(month=1, day=1), today
    elif period_type == 'custom' and start_str and end_str:
        start = datetime.strptime(start_str, '%Y-%m-%d').date()
        end = datetime.strptime(end_str, '%Y-%m-%d').date()
        return start, end
    else:
        # 默认本月
        return today.replace(day=1), today



# ========== 统计函数 ==========

def get_billing_stats(start_date, end_date):
    # 应收：筛选 period_start 在范围内的账单
    bills = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_start <= end_date
    ).all()
    total_receivable = sum(b.total_amount for b in bills)
    bill_count = len(bills)
    
    # 已收：筛选 payment_date 在范围内的付款记录（实收应基于付款日期，但用户可能希望看到该时间段内的实收，所以按 payment_date 过滤）
    payments = PaymentRecord.query.filter(
        PaymentRecord.payment_date >= start_date,
        PaymentRecord.payment_date <= end_date
    ).all()
    total_received = sum(p.amount for p in payments)
    
    # 预期未收：筛选 period_start 在范围内且逾期未结清的账单余额
    today = datetime.now().date()
    overdue_total = 0
    overdue_bills = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_start <= end_date,
        RentBill.status.in_(['pending', 'partial']),
        RentBill.period_end < today
    ).all()
    for bill in overdue_bills:
        paid = sum(p.amount for p in PaymentRecord.query.filter_by(bill_id=bill.id).all())
        overdue_total += (bill.total_amount - paid)
    
    return {
        'total_receivable': round(total_receivable, 2),
        'total_received': round(total_received, 2),
        'bill_count': bill_count,
        'overdue_total': round(overdue_total, 2),
    }

def get_external_bills(start_date, end_date):
    """获取外部账单支出（供电局+水业公司）"""
    result = {
        'total': 0,
        'items': [],
        'count': 0,
        'electric': 0,
        'water': 0
    }
    
    # 电费账单（使用 total_amount 字段）
    electric_bills = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start >= start_date,
        PowerCompanyBill.period_end <= end_date
    ).all()
    for bill in electric_bills:
        amount = bill.total_amount or 0
        result['electric'] += amount
        result['items'].append({
            'type': '电费',
            'amount': amount,
            'source': '供电局',
            'date': bill.period_end,
            'note': f"用电 {bill.total_kwh or 0} 度"
        })
    
    # 水费账单
    water_bills = ExternalBill.query.filter(
        ExternalBill.resource_type == 'water',
        ExternalBill.period_start >= start_date,
        ExternalBill.period_end <= end_date
    ).all()
    for bill in water_bills:
        amount = bill.total_amount or 0
        result['water'] += amount
        result['items'].append({
            'type': '水费',
            'amount': amount,
            'source': '水业公司',
            'date': bill.period_end,
            'note': f"用水 {bill.total_usage or 0} 吨"
        })
    
    result['total'] = round(result['electric'] + result['water'], 2)
    result['count'] = len(result['items'])
    return result


def get_internal_expenses(start_date, end_date):
    """获取内部统计支出（抄表数据+公共支出+维修费）"""
    result = {
        'total': 0,
        'electric': 0,
        'water': 0,
        'public': 0,
        'repair': 0,
        'items': []
    }
    
    # 电费（基于 DailyStat）
    total_electric = DailyStat.query.with_entities(
        func.sum(DailyStat.total_cost)
    ).filter(
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).scalar() or 0
    result['electric'] = round(total_electric, 2)
    result['items'].append({
        'type': '电费',
        'amount': total_electric,
        'source': '内部统计',
        'date': end_date,
        'note': '基于抄表数据计算'
    })
    
    # 水费（基于 MeterReading）
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    # 冷水：取时间段内首尾差值
    cold_readings = MeterReading.query.filter(
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()
    cold_usage = 0
    if len(cold_readings) >= 2:
        cold_usage = cold_readings[-1].reading_value - cold_readings[0].reading_value
        cold_usage = max(0, cold_usage)
    
    hot_readings = MeterReading.query.filter(
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()
    hot_usage = 0
    if len(hot_readings) >= 2:
        hot_usage = hot_readings[-1].reading_value - hot_readings[0].reading_value
        hot_usage = max(0, hot_usage)
    
    total_water = round((cold_usage * cold_price) + (hot_usage * hot_price), 2)
    result['water'] = total_water
    result['items'].append({
        'type': '水费',
        'amount': total_water,
        'source': '内部统计',
        'date': end_date,
        'note': f'冷水 {cold_usage} 吨 × ¥{cold_price} + 热水 {hot_usage} 吨 × ¥{hot_price}'
    })
    
    # 公共支出
    public_expenses = PublicExpense.query.filter(
        PublicExpense.expense_date >= start_date,
        PublicExpense.expense_date <= end_date
    ).all()
    total_public = sum(e.amount for e in public_expenses)
    result['public'] = round(total_public, 2)
    for e in public_expenses:
        result['items'].append({
            'type': '公共支出',
            'sub_type': e.expense_type,
            'amount': e.amount,
            'source': '公共支出',
            'date': e.expense_date,
            'note': e.note
        })
    
    # 维修费（房东承担）
    repair_expenses = RepairExpense.query.filter(
        RepairExpense.repair_date >= start_date,
        RepairExpense.repair_date <= end_date,
        RepairExpense.cost_owner == 'landlord'
    ).all()
    total_repair = sum(r.amount for r in repair_expenses)
    result['repair'] = round(total_repair, 2)
    for r in repair_expenses:
        result['items'].append({
            'type': '维修费',
            'amount': r.amount,
            'source': '维修',
            'date': r.repair_date,
            'note': r.repair_item
        })
    
    result['total'] = round(result['electric'] + result['water'] + result['public'] + result['repair'], 2)
    return result


# ========== 主页面 ==========

# routes/billing.py (完整 overview 函数)
# @bp.route('/overview')
# def overview():
#     today = datetime.now().date()
    
#     # 获取筛选参数
#     period_type = request.args.get('period', 'month')
#     start_str = request.args.get('start')
#     end_str = request.args.get('end')
#     status_filter = request.args.get('status', 'all')
#     room_id = request.args.get('room_id', type=int)
#     view_mode = request.args.get('view', 'card')
    
#     start_date, end_date = get_period_range(period_type, start_str, end_str)
    
#     # ===== 账单列表（按时间范围筛选） =====
#     query = RentBill.query.filter(
#         RentBill.period_start >= start_date,
#         RentBill.period_start <= end_date
#     )
    
#     if room_id:
#         query = query.filter(RentBill.room_id == room_id)
#     if status_filter == 'pending':
#         query = query.filter(RentBill.status == 'pending')
#     elif status_filter == 'paid':
#         query = query.filter(RentBill.status == 'paid')
#     elif status_filter == 'partial':
#         query = query.filter(RentBill.status == 'partial')
#     elif status_filter == 'overdue':
#         query = query.filter(
#             RentBill.status.in_(['pending', 'partial']),
#             RentBill.period_end < today
#         )
    
#     bills = query.order_by(RentBill.period_start.desc(), RentBill.room_id.asc()).all()
    
#     # 补充已收金额
#     for bill in bills:
#         payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
#         bill.paid_amount = sum(p.amount for p in payments)
#         bill.balance = bill.total_amount - bill.paid_amount
#         bill.is_overdue = bill.period_end < today and bill.status in ['pending', 'partial']
#         # if '-' in bill.bill_month and bill.bill_month.count('-') == 2:
#         if '~' in bill.bill_month:
#             bill.bill_type = 'term'
#         else:
#             bill.bill_type = 'monthly'
    
#     # ===== 顶部统计卡片（基于筛选后的账单） =====
#     total_receivable = sum(b.total_amount for b in bills)
#     bill_count = len(bills)
    
#     # 实收
#     payments = PaymentRecord.query.filter(
#         PaymentRecord.payment_date >= start_date,
#         PaymentRecord.payment_date <= end_date
#     ).all()
#     total_received = sum(p.amount for p in payments)
    
#     # 逾期未收
#     overdue_total = 0
#     overdue_bills = RentBill.query.filter(
#         RentBill.status.in_(['pending', 'partial']),
#         RentBill.period_end < today
#     ).all()
#     for bill in overdue_bills:
#         paid = sum(p.amount for p in PaymentRecord.query.filter_by(bill_id=bill.id).all())
#         overdue_total += (bill.total_amount - paid)
    
#     # 外部账单
#     external_bills = get_external_bills(start_date, end_date)
#     # 内部统计
#     internal_expenses = get_internal_expenses(start_date, end_date)
    
#     # 差异
#     diff = round(external_bills['total'] - internal_expenses['total'], 2)
#     diff_pct = round(diff / internal_expenses['total'] * 100, 1) if internal_expenses['total'] > 0 else 0
#     if external_bills['total'] == 0 and internal_expenses['total'] == 0:
#         diff_status = 'no_data'
#     elif diff >= 0:
#         diff_status = 'normal'
#     else:
#         diff_status = 'warning'
    
#     # 房间列表（筛选用）
#     rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
#     # ===== 按楼层分组（用于卡片视图） =====
#     room_bill_map = {}
#     for bill in bills:
#         rid = bill.room_id
#         if rid not in room_bill_map:
#             room_bill_map[rid] = {
#                 'room': bill.room,
#                 'total_amount': 0,
#                 'bill_count': 0,
#                 'bills': []
#             }
#         room_bill_map[rid]['total_amount'] += bill.total_amount
#         room_bill_map[rid]['bill_count'] += 1
#         room_bill_map[rid]['bills'].append(bill)
    
#     floors = {}
#     for rid, data in room_bill_map.items():
#         floor = data['room'].floor
#         if floor not in floors:
#             floors[floor] = []
#         floors[floor].append(data)
    
#     sorted_floors = sorted(floors.items(), key=lambda x: x[0])
    
#     return render_template('billing/overview.html',
#                          now=datetime.now(),
#                          start_date=start_date,
#                          end_date=end_date,
#                          period_type=period_type,
#                          total_receivable=round(total_receivable, 2),
#                          total_received=round(total_received, 2),
#                          bill_count=bill_count,
#                          overdue_total=round(overdue_total, 2),
#                          external_bills=external_bills,
#                          internal_expenses=internal_expenses,
#                          diff=diff,
#                          diff_pct=diff_pct,
#                          diff_status=diff_status,
#                          bills=bills,
#                          rooms=rooms,
#                          status_filter=status_filter,
#                          room_id=room_id,
#                          view_mode=view_mode,
#                          sorted_floors=sorted_floors)

@bp.route('/overview')
def overview():
    today = datetime.now().date()

    # 获取筛选参数
    period_type = request.args.get('period', 'month')
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    status_filter = request.args.get('status', 'all')
    room_id_filter = request.args.get('room_id', type=int)
    view_mode = request.args.get('view', 'card')

    start_date, end_date = get_period_range(period_type, start_str, end_str)

    # ===== 1. 获取所有活跃房间 =====
    all_rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    # ===== 2. 获取所有活跃租约（映射到房间） =====
    active_tenancies = TenancyRecord.query.filter_by(status='active').all()
    tenancy_by_room = {t.room_id: t for t in active_tenancies}

    # ===== 3. 查询时间范围内的所有账单（按 period_start 筛选） =====
    bills_in_period = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_start <= end_date
    ).all()

    bills_by_room = {}
    for bill in bills_in_period:
        if bill.room_id not in bills_by_room:
            bills_by_room[bill.room_id] = []
        bills_by_room[bill.room_id].append(bill)

    # ===== 4. 构建每个房间的展示数据 =====
    room_bill_data = []
    total_receivable = 0
    total_received = 0
    total_bills = 0

    for room in all_rooms:
        # 房间筛选
        if room_id_filter and room.id != room_id_filter:
            continue

        tenancy = tenancy_by_room.get(room.id)
        room_bills = bills_by_room.get(room.id, [])

        # 状态筛选（支持额外筛选选项）
        if status_filter != 'all':
            if status_filter == 'has_bill' and not room_bills:
                continue
            if status_filter == 'no_bill' and room_bills:
                continue
            if status_filter == 'vacant' and tenancy:
                continue
            if status_filter == 'rented' and not tenancy:
                continue

        # 计算账单汇总
        total_amount = sum(b.total_amount for b in room_bills)
        electricity_total = sum(b.electricity_amount for b in room_bills)
        water_total = sum(b.cold_water_amount + b.hot_water_amount for b in room_bills)
        total_bills += len(room_bills)
        total_receivable += total_amount

        # 计算已收
        paid_amount = 0
        for bill in room_bills:
            payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
            paid_amount += sum(p.amount for p in payments)
        total_received += paid_amount

        balance = total_amount - paid_amount

        # 计算未收比例
        if total_amount > 0:
            unpaid_ratio = balance / total_amount
        else:
            unpaid_ratio = 0

        # ===== 判断房间状态 =====
        if tenancy:
            if room_bills:
                # 有账单：正常状态
                if balance <= 0.01:
                    room_status = 'settled'
                elif balance < total_amount * 0.5:
                    room_status = 'partial'
                else:
                    room_status = 'unpaid'
            else:
                # 有租约但无账单（首月或未来月份）
                # 检查是否有首月付款记录（租金+押金）
                payments = PaymentRecord.query.filter_by(tenancy_id=tenancy.id).all()
                if payments:
                    # 有付款记录，说明是首月已收
                    paid_amount = sum(p.amount for p in payments)
                    # 首月应收 = 月租 + 押金（作为显示用）
                    total_amount = tenancy.monthly_rent + (tenancy.deposit or 0)
                    balance = total_amount - paid_amount
                    unpaid_ratio = 0 if balance <= 0 else 1
                    room_status = 'first_month_paid'
                else:
                    # 无付款记录，可能是未来月份
                    room_status = 'future_month'
                    total_amount = 0
                    paid_amount = 0
                    balance = 0
                    unpaid_ratio = 0
        else:
            # 无租约
            room_status = 'vacant'

        # ===== 判断房间类别 =====
        if room.room_type in ['分户出租', '商铺']:
            category = 'income'
        elif room.room_type in ['房东自住', '商铺自营']:
            category = 'landlord'
        elif room.room_type == '公共用电':
            category = 'public'
        else:
            category = 'other'

        category_label = {
            'income': '🏠 出租',
            'landlord': '🏡 自用',
            'public': '⚡ 公共',
            'other': '📦 其他'
        }.get(category, '📦 其他')

        room_bill_data.append({
            'room': room,
            'tenancy': tenancy,
            'bills': room_bills,
            'total_amount': total_amount,
            'paid_amount': paid_amount,
            'balance': balance,
            'total_balance': balance,
            'unpaid_ratio': unpaid_ratio,
            'bill_count': len(room_bills),
            'status': room_status,
            'has_tenancy': tenancy is not None,
            'has_bill': len(room_bills) > 0,
            'category': category,
            'category_label': category_label,
            'electricity_total': electricity_total,
            'water_total': water_total
        })

    # ===== 5. 按楼层分组 =====
    floors = {}
    for data in room_bill_data:
        floor = data['room'].floor
        if floor not in floors:
            floors[floor] = []
        floors[floor].append(data)
    sorted_floors = sorted(floors.items(), key=lambda x: x[0])

    # ===== 6. 所有账单列表（用于列表视图和逾期统计） =====
    all_bills = [bill for bill_list in bills_by_room.values() for bill in bill_list]

    # ===== 6.1 为每个 bill 补充动态属性 =====
    for bill in all_bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        bill.paid_amount = sum(p.amount for p in payments)
        bill.balance = bill.total_amount - bill.paid_amount
        bill.is_overdue = bill.period_end < today and bill.status in ['pending', 'partial']
        if '~' in bill.bill_month:
            bill.bill_type = 'term'
        else:
            bill.bill_type = 'monthly'

    # ===== 7. 逾期统计 =====
    overdue_unpaid_total = 0
    overdue_unpaid_count = 0
    overdue_negotiated_total = 0
    overdue_negotiated_count = 0
    overdue_waived_total = 0
    overdue_waived_count = 0

    for bill in all_bills:
        if bill.period_end >= today or bill.status == 'waived':
            continue
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        balance = bill.total_amount - paid

        if bill.status == 'paid':
            if balance == 0:
                overdue_negotiated_total += bill.total_amount
                overdue_negotiated_count += 1
            else:
                overdue_negotiated_total += paid
                overdue_negotiated_count += 1
        elif bill.status == 'partial':
            if paid > 0:
                overdue_negotiated_total += paid
                overdue_negotiated_count += 1
            if balance > 0:
                overdue_unpaid_total += balance
                overdue_unpaid_count += 1
        elif bill.status == 'pending':
            overdue_unpaid_total += bill.total_amount
            overdue_unpaid_count += 1
        elif bill.status == 'waived':
            overdue_waived_total += bill.total_amount
            overdue_waived_count += 1

    # ===== 8. 外部账单与内部支出 =====
    external_bills = get_external_bills(start_date, end_date)
    internal_expenses = get_internal_expenses(start_date, end_date)

    diff = round(external_bills['total'] - internal_expenses['total'], 2)
    diff_pct = round(diff / internal_expenses['total'] * 100, 1) if internal_expenses['total'] > 0 else 0
    if external_bills['total'] == 0 and internal_expenses['total'] == 0:
        diff_status = 'no_data'
    elif diff >= 0:
        diff_status = 'normal'
    else:
        diff_status = 'warning'

    # ===== 8.1 计算房东支出（公共用电 + 房东自住 + 空置房间） =====
    from utils.calc import get_cross_period_usage
    from utils.config_utils import get_cold_water_price, get_hot_water_price

    landlord_expenses = {
        'electric': 0.0,
        'water': 0.0,
        'total': 0.0,
        'rooms': [],
        'empty_rooms': []
    }

    # 获取所有已出租的房间ID
    rented_room_ids = [t.room_id for t in active_tenancies]

    # ===== 1. 公共用电 + 房东自住 =====
    expense_rooms = [r for r in all_rooms if r.room_type in ['公共用电', '房东自住', '商铺自营']]

    for room in expense_rooms:
        # 电费
        cross_kwh, _, _, _ = get_cross_period_usage(
            room.id, start_date, end_date, resource_type='electric'
        )
        if cross_kwh is not None and cross_kwh > 0:
            electricity_cost = round(cross_kwh * room.price_per_kwh, 2)
        else:
            electricity_cost = 0

        # 水费
        cold_usage, _, _, _ = get_cross_period_usage(
            room.id, start_date, end_date, resource_type='cold_water'
        )
        hot_usage, _, _, _ = get_cross_period_usage(
            room.id, start_date, end_date, resource_type='hot_water'
        )
        cold_price = get_cold_water_price()
        hot_price = get_hot_water_price()
        water_cost = round((cold_usage or 0) * cold_price + (hot_usage or 0) * hot_price, 2)

        landlord_expenses['electric'] += electricity_cost
        landlord_expenses['water'] += water_cost
        landlord_expenses['rooms'].append({
            'room': room,
            'electricity': electricity_cost,
            'water': water_cost,
            'total': electricity_cost + water_cost
        })

    # ===== 2. 新增：空置房间（分户出租但无活跃租约） =====
    empty_rooms = [r for r in all_rooms if r.room_type == '分户出租' and r.id not in rented_room_ids]

    for room in empty_rooms:
        # 电费
        cross_kwh, _, _, _ = get_cross_period_usage(
            room.id, start_date, end_date, resource_type='electric'
        )
        if cross_kwh is not None and cross_kwh > 0:
            electricity_cost = round(cross_kwh * room.price_per_kwh, 2)
        else:
            electricity_cost = 0

        # 水费
        cold_usage, _, _, _ = get_cross_period_usage(
            room.id, start_date, end_date, resource_type='cold_water'
        )
        hot_usage, _, _, _ = get_cross_period_usage(
            room.id, start_date, end_date, resource_type='hot_water'
        )
        cold_price = get_cold_water_price()
        hot_price = get_hot_water_price()
        water_cost = round((cold_usage or 0) * cold_price + (hot_usage or 0) * hot_price, 2)

        landlord_expenses['electric'] += electricity_cost
        landlord_expenses['water'] += water_cost
        landlord_expenses['empty_rooms'].append({
            'room': room,
            'electricity': electricity_cost,
            'water': water_cost,
            'total': electricity_cost + water_cost,
            'status': '空置'
        })

    landlord_expenses['electric'] = round(landlord_expenses['electric'], 2)
    landlord_expenses['water'] = round(landlord_expenses['water'], 2)
    landlord_expenses['total'] = round(landlord_expenses['electric'] + landlord_expenses['water'], 2)

    # ===== 9. 渲染模板 =====
    return render_template('billing/overview.html',
                           now=datetime.now(),
                           start_date=start_date,
                           end_date=end_date,
                           period_type=period_type,
                           total_receivable=round(total_receivable, 2),
                           total_received=round(total_received, 2),
                           bill_count=total_bills,
                           overdue_unpaid_total=round(overdue_unpaid_total, 2),
                           overdue_unpaid_count=overdue_unpaid_count,
                           overdue_negotiated_total=round(overdue_negotiated_total, 2),
                           overdue_negotiated_count=overdue_negotiated_count,
                           overdue_waived_total=round(overdue_waived_total, 2),
                           overdue_waived_count=overdue_waived_count,
                           external_bills=external_bills,
                           internal_expenses=internal_expenses,
                           diff=diff,
                           diff_pct=diff_pct,
                           diff_status=diff_status,
                           bills=all_bills,
                           rooms=all_rooms,
                           status_filter=status_filter,
                           room_id=room_id_filter,
                           view_mode=view_mode,
                           sorted_floors=sorted_floors,
                           landlord_expenses=landlord_expenses)
    
# ========== 支出明细页面 ==========

@bp.route('/expense_detail')
def expense_detail():
    """支出明细页面"""
    period_type = request.args.get('period', 'month')
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    start_date, end_date = get_period_range(period_type, start_str, end_str)
    
    external_bills = get_external_bills(start_date, end_date)
    internal_expenses = get_internal_expenses(start_date, end_date)
    
    diff = round(external_bills['total'] - internal_expenses['total'], 2)
    
    return render_template('billing/expense_detail.html',
                         start_date=start_date,
                         end_date=end_date,
                         external_bills=external_bills,
                         internal_expenses=internal_expenses,
                         diff=diff)


# ========== 生成账单 ==========

@bp.route('/generate', methods=['POST'])
def generate():
    """手动触发生成账单，支持时间范围批量生成"""
    from utils.billing import generate_bills_for_month
    
    year = request.form.get('year', type=int)
    month = request.form.get('month', type=int)
    start_str = request.form.get('start_date')
    end_str = request.form.get('end_date')
    period_type = request.form.get('period_type', 'month')
    
    if start_str and end_str:
        # 自定义时间范围：生成该范围内所有月份的账单
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
        
        total_new = 0
        total_updated = 0
        current = start_date.replace(day=1)
        end_month = end_date.replace(day=1)
        
        while current <= end_month:
            y = current.year
            m = current.month
            new_count, updated_count = generate_bills_for_month(y, m, force_update=True)
            total_new += new_count
            total_updated += updated_count
            
            if m == 12:
                current = datetime(y + 1, 1, 1).date()
            else:
                current = datetime(y, m + 1, 1).date()
        
        flash(f'已生成 {total_new} 条新账单，更新 {total_updated} 条（{start_str} ~ {end_str}）', 'success')

        for room in Room.query.all():
            sync_room_page(room.id)
            sync_index_page()
            flash(f'已生成 {total_new} 条新账单，更新 {total_updated} 条，知识库已同步', 'success')
            
        return redirect(url_for('billing.overview', period=period_type, start=start_str, end=end_str))
    
    elif year and month:
        # 单月生成
        new_count, updated_count = generate_bills_for_month(year, month, force_update=True)
        flash(f'账单已处理（{year}-{month:02d}）：新增 {new_count} 条，更新 {updated_count} 条', 'success')

        for room in Room.query.all():
            sync_room_page(room.id)
            sync_index_page()
            flash(f'已生成 {total_new} 条新账单，更新 {total_updated} 条，知识库已同步', 'success')
                    
        return redirect(url_for('billing.overview', period=period_type, year=year, month=month))
    
    else:
        # 默认：生成当前月份
        today = datetime.now().date()
        new_count, updated_count = generate_bills_for_month(today.year, today.month, force_update=True)
        flash(f'账单已处理（{today.year}-{today.month:02d}）：新增 {new_count} 条，更新 {updated_count} 条', 'success')
        
        for room in Room.query.all():
            sync_room_page(room.id)
            sync_index_page()
            flash(f'已生成 {total_new} 条新账单，更新 {total_updated} 条，知识库已同步', 'success')
        
        return redirect(url_for('billing.overview', period='month'))


# ========== API：账单详情 ==========

@bp.route('/api/bill/<int:bill_id>')
def api_bill_detail(bill_id):
    bill = RentBill.query.get_or_404(bill_id)
    payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
    paid = sum(p.amount for p in payments)
    
    # ===== 判断是否为按租期账单 =====
    is_term = '~' in bill.bill_month
    
    # ===== 计算用量和单价 =====
    # 电费：用电量 = 电费 / 电价
    room = bill.room
    price_per_kwh = room.price_per_kwh or 1.0
    electricity_usage = round(bill.electricity_amount / price_per_kwh, 2) if price_per_kwh > 0 else 0
    
    # 水费：从配置获取单价
    from utils.config_utils import get_cold_water_price, get_hot_water_price
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    cold_usage = round(bill.cold_water_amount / cold_price, 2) if cold_price > 0 else 0
    hot_usage = round(bill.hot_water_amount / hot_price, 2) if hot_price > 0 else 0
    
    # ===== 房租周期和水电周期 =====
    rent_period_label = None
    water_period_start = None
    water_period_end = None
    water_period_label = None
    is_first_month = False
    
    if is_term:
        rent_period_label = f"{bill.period_start.strftime('%m/%d')}~{bill.period_end.strftime('%m/%d')}"
        tenancy = bill.tenancy
        if tenancy:
            if bill.period_start == tenancy.start_date:
                is_first_month = True
            else:
                collection_day = tenancy.collection_day or tenancy.start_date.day
                current_collection = bill.period_start
                if current_collection.month == 1:
                    prev_collection = datetime(current_collection.year - 1, 12, collection_day).date()
                else:
                    prev_collection = datetime(current_collection.year, current_collection.month - 1, collection_day).date()
                water_period_start = prev_collection
                # water_period_end = current_collection - timedelta(days=1)
                water_period_end = current_collection
                water_period_label = f"{water_period_start.strftime('%m/%d')}~{water_period_end.strftime('%m/%d')}"
    
    return jsonify({
        'id': bill.id,
        'room_name': bill.room.name,
        'room_id': bill.room_id,
        'tenant_name': bill.tenancy.tenant_name if bill.tenancy else '',
        'period_start': bill.period_start.strftime('%Y-%m-%d'),
        'period_end': bill.period_end.strftime('%Y-%m-%d'),
        'bill_month': bill.bill_month,
        'bill_type': '按租期' if is_term else '自然月',
        'is_term': is_term,
        'is_first_month': is_first_month,
        'rent_period_label': rent_period_label,
        'water_period_start': water_period_start.strftime('%Y-%m-%d') if water_period_start else None,
        'water_period_end': water_period_end.strftime('%Y-%m-%d') if water_period_end else None,
        'water_period_label': water_period_label,
        # ===== 费用明细（含用量和单价） =====
        'rent_amount': bill.rent_amount,
        'electricity_amount': bill.electricity_amount,
        'electricity_usage': electricity_usage,
        'electricity_price': price_per_kwh,
        'cold_water_amount': bill.cold_water_amount,
        'cold_water_usage': cold_usage,
        'cold_water_price': cold_price,
        'hot_water_amount': bill.hot_water_amount,
        'hot_water_usage': hot_usage,
        'hot_water_price': hot_price,
        'public_share_amount': bill.public_share_amount,
        'other_amount': bill.other_amount,
        'total_amount': bill.total_amount,
        'paid_amount': paid,
        'balance': bill.total_amount - paid,
        'status': bill.status,
        'payments': [{
            'id': p.id,
            'date': p.payment_date.strftime('%Y-%m-%d') if p.payment_date else None,
            'amount': p.amount,
            'method': p.payment_method,
            'note': p.note
        } for p in payments],
        'days_overdue': (datetime.now().date() - bill.period_end).days if bill.period_end < datetime.now().date() and bill.status in ['pending', 'partial'] else 0
    })


# ========== API：标记已收 ==========

# @bp.route('/api/mark_paid/<int:bill_id>', methods=['POST'])
# def api_mark_paid(bill_id):
#     bill = RentBill.query.get_or_404(bill_id)
#     data = request.get_json()
#     action = data.get('action', 'add')  # 'add' 或 'undo'
    
#     if action == 'undo':
#         # ===== 撤销最后一条收款记录 =====
#         payments = PaymentRecord.query.filter_by(bill_id=bill.id).order_by(
#             PaymentRecord.id.desc()
#         ).all()
        
#         if not payments:
#             return jsonify({'error': '没有可撤销的收款记录'}), 400
        
#         last_payment = payments[0]
#         payment_id = last_payment.id
#         amount = last_payment.amount
        
#         # 删除记录
#         db.session.delete(last_payment)
        
#         # 重新计算账单状态
#         remaining_payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
#         total_paid = sum(p.amount for p in remaining_payments)
        
#         if total_paid == 0:
#             bill.status = 'pending'
#         elif total_paid >= bill.total_amount:
#             bill.status = 'paid'
#         else:
#             bill.status = 'partial'
#         bill.updated_at = datetime.now()
#         db.session.commit()
        
#         return jsonify({
#             'status': 'ok',
#             'action': 'undo',
#             'deleted_payment_id': payment_id,
#             'deleted_amount': amount,
#             'new_status': bill.status,
#             'new_paid_amount': total_paid,
#             'message': f'已撤销收款 ¥{amount:.2f}，记录ID: {payment_id}'
#         })
    
#     # ===== 原有添加收款逻辑 =====
#     amount = data.get('amount')
#     if amount is None or amount <= 0:
#         return jsonify({'error': '无效金额'}), 400
    
#     payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
#     paid = sum(p.amount for p in payments)
#     balance = bill.total_amount - paid
    
#     if amount >= 999999:
#         amount = balance
    
#     if amount > balance:
#         return jsonify({'error': '金额超过余额'}), 400
    
#     payment = PaymentRecord(
#         room_id=bill.room_id,
#         bill_id=bill.id,
#         tenancy_id=bill.tenancy_id,
#         amount=amount,
#         payment_date=datetime.now().date(),
#         payment_method=data.get('method', 'manual'),
#         note=data.get('note', '')
#     )
#     db.session.add(payment)
    
#     new_paid = paid + amount
#     if new_paid >= bill.total_amount:
#         bill.status = 'paid'
#     else:
#         bill.status = 'partial'
#     bill.updated_at = datetime.now()
#     db.session.commit()
    
#     return jsonify({
#         'status': 'ok',
#         'action': 'add',
#         'payment_id': payment.id,
#         'new_status': bill.status,
#         'new_paid_amount': new_paid,
#         'message': f'✅ 已记录收款 ¥{amount:.2f}'
#     })


# ========== 兼容旧路由 ==========

@bp.route('/')
def index():
    return redirect(url_for('billing.overview'))


@bp.route('/<int:bill_id>/mark_paid', methods=['POST'])
def mark_paid(bill_id):
    bill = RentBill.query.get_or_404(bill_id)
    bill.status = 'paid'
    bill.updated_at = datetime.now()
    payment = PaymentRecord(
        room_id=bill.room_id,
        bill_id=bill.id,
        tenancy_id=bill.tenancy_id,
        amount=bill.total_amount,
        payment_date=datetime.now().date(),
        payment_method='manual',
        note='系统标记已收'
    )
    db.session.add(payment)
    db.session.commit()
    flash('账单已标记为已收', 'success')
    return redirect(url_for('billing.overview', period='month'))

@bp.route('/tenancy/<int:tenancy_id>')
def tenancy_detail(tenancy_id):
    """查看特定租约的账单历史"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    bills = RentBill.query.filter_by(tenancy_id=tenancy_id).order_by(RentBill.period_start.desc()).all()
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        bill.paid_amount = sum(p.amount for p in payments)
        bill.balance = bill.total_amount - bill.paid_amount
    return render_template('billing/tenancy_detail.html',
                         tenancy=tenancy,
                         bills=bills,
                         now=datetime.now())

from datetime import timedelta  # 确保顶部已导入

@bp.route('/room/<int:room_id>')
def room_bills(room_id):
    room = Room.query.get_or_404(room_id)
    
    # 获取时间范围参数
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    period_type = request.args.get('period', 'all')
    
    if start_str and end_str:
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
        bills = RentBill.query.filter(
            RentBill.room_id == room_id,
            RentBill.period_end >= start_date,
            RentBill.period_end <= end_date
        ).order_by(RentBill.period_start.desc()).all()
    else:
        bills = RentBill.query.filter_by(room_id=room_id).order_by(RentBill.period_start.desc()).all()
        start_date = None
        end_date = None
    
    # 补充动态属性
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        bill.paid_amount = sum(p.amount for p in payments)
        bill.balance = bill.total_amount - bill.paid_amount
        if '~' in bill.bill_month:
            bill.bill_type = 'term'
        else:
            bill.bill_type = 'monthly'
    
    tenancies = TenancyRecord.query.filter_by(room_id=room_id).order_by(TenancyRecord.start_date.desc()).all()
    total_receivable = sum(b.total_amount for b in bills)
    
    # ===== 预计算日期（用于模板筛选器） =====
    today = datetime.now().date()
    month_start = today.replace(day=1)
    month_end = today
    last_month_end = month_start - timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)
    
    return render_template('billing/room_bills.html',
                         room=room,
                         bills=bills,
                         tenancies=tenancies,
                         start_date=start_date,
                         end_date=end_date,
                         total_receivable=round(total_receivable, 2),
                         period_type=period_type,
                         now=datetime.now(),
                         # ===== 新增日期变量 =====
                         month_start_str=month_start.strftime('%Y-%m-%d'),
                         month_end_str=month_end.strftime('%Y-%m-%d'),
                         last_month_start_str=last_month_start.strftime('%Y-%m-%d'),
                         last_month_end_str=last_month_end.strftime('%Y-%m-%d'))

@bp.route('/api/payment_records')
def api_payment_records():
    """获取实收记录列表（按时间范围）"""
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    room_id = request.args.get('room_id', type=int)
    
    if start_str and end_str:
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
        query = PaymentRecord.query.filter(
            PaymentRecord.payment_date >= start_date,
            PaymentRecord.payment_date <= end_date
        )
    else:
        # 默认本月
        today = datetime.now().date()
        start_date = today.replace(day=1)
        end_date = today
        query = PaymentRecord.query.filter(
            PaymentRecord.payment_date >= start_date,
            PaymentRecord.payment_date <= end_date
        )
    
    if room_id:
        query = query.filter(PaymentRecord.room_id == room_id)
    
    records = query.order_by(PaymentRecord.payment_date.desc()).all()
    
    result = []
    for r in records:
        bill = RentBill.query.get(r.bill_id)
        result.append({
            'id': r.id,
            'room_name': r.room.name if r.room else '未知',
            'bill_month': bill.bill_month if bill else '',
            'amount': r.amount,
            'payment_date': r.payment_date.strftime('%Y-%m-%d'),
            'method': r.payment_method,
            'note': r.note,
            'bill_id': r.bill_id
        })
    
    return jsonify(result)

# def generate_initial_bill(tenancy, start_date):
#     """生成首月账单（仅含租金）"""
#     room = tenancy.room
    
#     # 首月周期：签约日 ~ 下一个交租日前一天
#     collection_day = tenancy.collection_day or start_date.day
#     if start_date.month == 12:
#         next_collection = datetime(start_date.year + 1, 1, collection_day).date()
#     else:
#         next_collection = datetime(start_date.year, start_date.month + 1, collection_day).date()
#     period_end = next_collection - timedelta(days=1)
#     period_start = start_date
    
#     # 首月租金按天折算（如果是月中签约）
#     total_days = (period_end - period_start).days + 1
#     month_days = calendar.monthrange(start_date.year, start_date.month)[1]
#     rent_amount = round(tenancy.monthly_rent * total_days / month_days, 2)
    
#     bill = RentBill(
#         room_id=room.id,
#         tenancy_id=tenancy.id,
#         bill_month=f"{start_date.strftime('%Y-%m')}",
#         period_start=period_start,
#         period_end=period_end,
#         rent_amount=rent_amount,
#         electricity_amount=0,
#         cold_water_amount=0,
#         hot_water_amount=0,
#         public_share_amount=0,
#         other_amount=0,
#         total_amount=rent_amount,
#         status='pending',
#         rent_note=f'首月租金 ({period_start.strftime("%m/%d")}~{period_end.strftime("%m/%d")})'
#     )
#     db.session.add(bill)
#     return bill

# def generate_bill_for_tenancy(tenancy, ref_date=None, force_update=True):
#     """生成每月账单（预收房租 + 当期水电）"""
#     if tenancy.billing_mode != 'term':
#         # 自然月逻辑...
#         pass
    
#     if ref_date is None:
#         ref_date = datetime.now().date()
    
#     room = tenancy.room
#     collection_day = tenancy.collection_day or tenancy.start_date.day
    
#     # 1. 确定水电费统计周期（上个月：上期交租日 ~ 本期交租日前一天）
#     if ref_date.day >= collection_day:
#         # 已过本月交租日
#         current_collection = datetime(ref_date.year, ref_date.month, collection_day).date()
#     else:
#         # 未到本月交租日
#         if ref_date.month == 1:
#             current_collection = datetime(ref_date.year - 1, 12, collection_day).date()
#         else:
#             current_collection = datetime(ref_date.year, ref_date.month - 1, collection_day).date()
    
#     # 上期交租日
#     if current_collection.month == 1:
#         prev_collection = datetime(current_collection.year - 1, 12, collection_day).date()
#     else:
#         prev_collection = datetime(current_collection.year, current_collection.month - 1, collection_day).date()
    
#     period_start = prev_collection
#     period_end = current_collection - timedelta(days=1)
    
#     # 水电费统计区间标签
#     period_label = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
    
#     # 2. 检查是否已存在该账单
#     existing = RentBill.query.filter_by(
#         room_id=room.id,
#         tenancy_id=tenancy.id,
#         bill_month=period_label
#     ).first()
    
#     if existing and not force_update:
#         return existing
    
#     # 3. 计算水电费
#     electricity_usage = get_room_electricity(room.id, period_start, period_end)
#     cold_water_usage = get_room_cold_water(room.id, period_start, period_end)
#     hot_water_usage = get_room_hot_water(room.id, period_start, period_end)
    
#     electricity_price = room.price_per_kwh or 1.0
#     cold_water_price = get_cold_water_price()
#     hot_water_price = get_hot_water_price()
    
#     electricity_amount = round(electricity_usage * electricity_price, 2)
#     cold_water_amount = round(cold_water_usage * cold_water_price, 2)
#     hot_water_amount = round(hot_water_usage * hot_water_price, 2)
#     public_share = get_public_share(room.id, period_start, period_end)
    
#     # 4. 房租：预收下个月
#     if current_collection.month == 12:
#         next_collection = datetime(current_collection.year + 1, 1, collection_day).date()
#     else:
#         next_collection = datetime(current_collection.year, current_collection.month + 1, collection_day).date()
    
#     rent_amount = tenancy.monthly_rent  # 整月租金
#     rent_note = f"预收 {current_collection.strftime('%m/%d')}~{next_collection.strftime('%m/%d')}"
    
#     total_amount = round(rent_amount + electricity_amount + cold_water_amount + hot_water_amount + public_share, 2)
    
#     if existing:
#         existing.rent_amount = rent_amount
#         existing.electricity_amount = electricity_amount
#         existing.cold_water_amount = cold_water_amount
#         existing.hot_water_amount = hot_water_amount
#         existing.public_share_amount = public_share
#         existing.total_amount = total_amount
#         existing.period_start = period_start
#         existing.period_end = period_end
#         existing.rent_note = rent_note
#         existing.updated_at = datetime.now()
#         db.session.commit()
#         return existing
#     else:
#         bill = RentBill(
#             room_id=room.id,
#             tenancy_id=tenancy.id,
#             bill_month=period_label,
#             period_start=period_start,
#             period_end=period_end,
#             rent_amount=rent_amount,
#             electricity_amount=electricity_amount,
#             cold_water_amount=cold_water_amount,
#             hot_water_amount=hot_water_amount,
#             public_share_amount=public_share,
#             other_amount=0,
#             total_amount=total_amount,
#             status='pending',
#             rent_note=rent_note
#         )
#         db.session.add(bill)
#         return bill

# ========== API：重新生成单个房间的账单 ==========
@bp.route('/api/mark_paid/<int:bill_id>', methods=['POST'])
def api_mark_paid(bill_id):
    """
    收款或撤销收款
    - action='add': 添加收款记录（默认）
    - action='undo': 撤销最后一笔收款记录
    """
    bill = RentBill.query.get_or_404(bill_id)
    data = request.get_json()
    
    if data is None:
        return jsonify({'error': '请求体必须是 JSON'}), 400
    
    action = data.get('action', 'add')
    
    # =========================================================
    # 1. 撤销最后一笔收款
    # =========================================================
    if action == 'undo':
        # 获取该账单的所有付款记录（按时间倒序）
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).order_by(
            PaymentRecord.created_at.desc()
        ).all()
        
        if not payments:
            return jsonify({'error': '没有可撤销的收款记录'}), 400
        
        last_payment = payments[0]
        payment_id = last_payment.id
        amount = last_payment.amount
        payment_date = last_payment.payment_date.strftime('%Y-%m-%d') if last_payment.payment_date else None
        
        # 删除记录
        db.session.delete(last_payment)
        
        # 重新计算账单状态
        remaining_payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        total_paid = sum(p.amount for p in remaining_payments)
        
        if total_paid == 0:
            bill.status = 'pending'
        elif total_paid >= bill.total_amount:
            bill.status = 'paid'
        else:
            bill.status = 'partial'
        bill.updated_at = datetime.now()
        db.session.commit()
        
        return jsonify({
            'status': 'ok',
            'action': 'undo',
            'deleted_payment_id': payment_id,
            'deleted_amount': amount,
            'deleted_date': payment_date,
            'new_status': bill.status,
            'new_paid_amount': round(total_paid, 2),
            'message': f'已撤销收款 ¥{amount:.2f}（记录ID: {payment_id}）'
        })
    
    # =========================================================
    # 2. 添加收款（原有逻辑）
    # =========================================================
    amount = data.get('amount')
    if amount is None or amount <= 0:
        return jsonify({'error': '无效金额'}), 400
    
    payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
    paid = sum(p.amount for p in payments)
    balance = bill.total_amount - paid
    
    if amount >= 999999:
        amount = balance
    
    if amount > balance:
        return jsonify({'error': f'金额超过余额（余额: ¥{balance:.2f}）'}), 400
    
    payment = PaymentRecord(
        room_id=bill.room_id,
        bill_id=bill.id,
        tenancy_id=bill.tenancy_id,
        amount=amount,
        payment_date=datetime.now().date(),
        payment_method=data.get('method', 'manual'),
        note=data.get('note', '')
    )
    db.session.add(payment)
    
    new_paid = paid + amount
    if new_paid >= bill.total_amount:
        bill.status = 'paid'
    else:
        bill.status = 'partial'
    bill.updated_at = datetime.now()
    db.session.commit()

    # from utils.wiki_sync import sync_bill_page, sync_room_page, sync_index_page
    sync_bill_page(bill_id)
    sync_room_page(bill.room_id)
    sync_index_page()
    
    return jsonify({
        'status': 'ok',
        'action': 'add',
        'payment_id': payment.id,
        'new_status': bill.status,
        'new_paid_amount': round(new_paid, 2),
        'message': f'✅ 已记录收款 ¥{amount:.2f}'
    })


# ========== API：重新生成单个房间的账单 ==========
@bp.route('/api/regenerate_room/<int:room_id>', methods=['POST'])
def api_regenerate_room(room_id):
    """重新生成指定房间的账单（只影响当前及未来月份）"""
    from utils.billing import generate_bills_for_month
    from datetime import datetime
    import time

    room = Room.query.get_or_404(room_id)
    tenancy = TenancyRecord.query.filter_by(room_id=room_id, status='active').first()

    if not tenancy:
        return jsonify({'error': '该房间没有活跃租约'}), 400

    today = datetime.now().date()
    current_month = today.replace(day=1)

    # ===== 1. 只删除当前月份及未来的账单 =====
    bills_to_delete = RentBill.query.filter(
        RentBill.room_id == room_id,
        RentBill.period_start >= current_month
    ).all()
    
    deleted_count = 0
    for bill in bills_to_delete:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).first()
        if payments:
            continue
        db.session.delete(bill)
        deleted_count += 1
    
    db.session.commit()
    time.sleep(0.1)

    # ===== 2. 重新生成账单 =====
    generated = 0
    current = current_month
    end_month = datetime(today.year + 1, today.month, 1).date()

    while current <= end_month:
        try:
            new_count, updated_count = generate_bills_for_month(
                current.year, current.month, force_update=False
            )
            generated += new_count
        except Exception as e:
            print(f"生成 {current.year}-{current.month} 失败: {e}")
        
        if current.month == 12:
            current = datetime(current.year + 1, 1, 1).date()
        else:
            current = datetime(current.year, current.month + 1, 1).date()

    return jsonify({
        'status': 'ok',
        'message': f'已删除 {deleted_count} 笔当前及未来账单（有付款记录的保留），重新生成 {generated} 笔账单',
        'deleted': deleted_count,
        'generated': generated
    })

# routes/billing.py - 在文件末尾添加

@bp.route('/export_bills')
def export_bills():
    """导出账务概览数据（Excel）"""
    from datetime import datetime
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    period_type = request.args.get('period', 'month')
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    status_filter = request.args.get('status', 'all')
    room_id_filter = request.args.get('room_id', type=int)
    
    start_date, end_date = get_period_range(period_type, start_str, end_str)
    
    # 获取账单数据
    bills = RentBill.query.filter(
        RentBill.period_end >= start_date,
        RentBill.period_end <= end_date
    ).all()
    
    if room_id_filter:
        bills = [b for b in bills if b.room_id == room_id_filter]
    
    if status_filter == 'pending':
        bills = [b for b in bills if b.status == 'pending']
    elif status_filter == 'paid':
        bills = [b for b in bills if b.status == 'paid']
    elif status_filter == 'partial':
        bills = [b for b in bills if b.status == 'partial']
    elif status_filter == 'overdue':
        bills = [b for b in bills if b.status in ['pending', 'partial'] and b.period_end < datetime.now().date()]
    
    # 创建 Excel
    wb = Workbook()
    ws = wb.active
    ws.title = '账务概览'
    
    # 样式
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='4A6CF7', end_color='4A6CF7', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center')
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # 标题
    ws.merge_cells('A1:K1')
    ws['A1'] = f'账务概览 - {start_date} 至 {end_date}'
    ws['A1'].font = Font(size=16, bold=True)
    ws['A1'].alignment = Alignment(horizontal='center')
    
    # 表头
    headers = ['房间', '租客', '账单周期', '房租', '电费', '冷水费', '热水费', '公共分摊', '合计', '已收', '余额', '状态']
    col_letters = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L']
    
    for i, header in enumerate(headers):
        cell = ws[f'{col_letters[i]}3']
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
    
    # 数据
    row = 4
    total_receivable = 0
    total_paid = 0
    total_balance = 0
    
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        balance = bill.total_amount - paid
        
        total_receivable += bill.total_amount
        total_paid += paid
        total_balance += balance
        
        ws[f'A{row}'] = bill.room.name if bill.room else '-'
        ws[f'B{row}'] = bill.tenancy.tenant_name if bill.tenancy else '-'
        ws[f'C{row}'] = bill.bill_month
        ws[f'D{row}'] = bill.rent_amount
        ws[f'E{row}'] = bill.electricity_amount
        ws[f'F{row}'] = bill.cold_water_amount
        ws[f'G{row}'] = bill.hot_water_amount
        ws[f'H{row}'] = bill.public_share_amount
        ws[f'I{row}'] = bill.total_amount
        ws[f'J{row}'] = paid
        ws[f'K{row}'] = balance
        ws[f'L{row}'] = bill.status
        
        for col in col_letters:
            ws[f'{col}{row}'].border = border
            ws[f'{col}{row}'].alignment = Alignment(horizontal='center' if col in ['A','B','C','L'] else 'right')
        
        row += 1
    
    # 合计行
    ws[f'A{row}'] = '合计'
    ws[f'A{row}'].font = Font(bold=True)
    ws[f'I{row}'] = round(total_receivable, 2)
    ws[f'J{row}'] = round(total_paid, 2)
    ws[f'K{row}'] = round(total_balance, 2)
    ws[f'I{row}'].font = Font(bold=True)
    ws[f'J{row}'].font = Font(bold=True)
    ws[f'K{row}'].font = Font(bold=True)
    
    # 列宽
    col_widths = {'A': 12, 'B': 12, 'C': 18, 'D': 12, 'E': 12, 'F': 12, 'G': 12, 'H': 12, 'I': 12, 'J': 12, 'K': 12, 'L': 12}
    for col, width in col_widths.items():
        ws.column_dimensions[col].width = width
    
    # 保存
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    filename = f'账务概览_{start_date}_至_{end_date}.xlsx'
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )