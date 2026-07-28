# routes/billing.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash, session
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading, Meter, PublicExpense, RepairExpense, PowerCompanyBill, ExternalBill, DailyStat
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
import calendar
from utils.config_utils import get_cold_water_price, get_hot_water_price

bp = Blueprint('billing', __name__, url_prefix='/billing')


# ========== 日期辅助 ==========

# def get_period_range(period_type, start_str=None, end_str=None):
#     """根据快捷按钮类型计算时间范围"""
#     today = datetime.now().date()
    
#     if period_type == 'today':
#         return today, today
#     elif period_type == 'month':
#         return today.replace(day=1), today
#     elif period_type == 'last_month':
#         first = today.replace(day=1)
#         start = (first - timedelta(days=1)).replace(day=1)
#         end = first - timedelta(days=1)
#         return start, end
#     elif period_type == 'half_year':
#         return today - timedelta(days=180), today
#     elif period_type == 'year_to_date':
#         return today.replace(month=1, day=1), today
#     elif period_type == 'custom':
#         if start_str and end_str:
#             start = datetime.strptime(start_str, '%Y-%m-%d').date()
#             end = datetime.strptime(end_str, '%Y-%m-%d').date()
#             return start, end
#         else:
#             return today.replace(day=1), today
#     else:
#         return today.replace(day=1), today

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
    room_id = request.args.get('room_id', type=int)
    view_mode = request.args.get('view', 'card')
    
    # 计算时间范围
    start_date, end_date = get_period_range(period_type, start_str, end_str)
    
    # 查询账单
    query = RentBill.query.filter(
        RentBill.period_start >= start_date,
        RentBill.period_start <= end_date
    )
    
    if room_id:
        query = query.filter(RentBill.room_id == room_id)
    
    if status_filter == 'pending':
        query = query.filter(RentBill.status == 'pending')
    elif status_filter == 'paid':
        query = query.filter(RentBill.status == 'paid')
    elif status_filter == 'partial':
        query = query.filter(RentBill.status == 'partial')
    elif status_filter == 'overdue':
        query = query.filter(
            RentBill.status.in_(['pending', 'partial']),
            RentBill.period_end < today
        )
    
    bills = query.order_by(RentBill.period_start.desc(), RentBill.room_id.asc()).all()
    
    # 补充已收金额
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        bill.paid_amount = sum(p.amount for p in payments)
        bill.balance = bill.total_amount - bill.paid_amount
        bill.is_overdue = bill.period_end < today and bill.status in ['pending', 'partial']
        if '~' in bill.bill_month:
            bill.bill_type = 'term'
        else:
            bill.bill_type = 'monthly'
    
    # ===== 统计卡片 =====
    total_receivable = sum(b.total_amount for b in bills)
    bill_count = len(bills)
    
    # 实收：付款日期在时间范围内
    payments = PaymentRecord.query.filter(
        PaymentRecord.payment_date >= start_date,
        PaymentRecord.payment_date <= end_date
    ).all()
    total_received = sum(p.amount for p in payments)
    
    # ===== 逾期统计（增强版） =====
    overdue_unpaid_total = 0      # 逾期未收总额
    overdue_unpaid_count = 0      # 逾期未收笔数
    overdue_negotiated_total = 0  # 协商已收总额
    overdue_negotiated_count = 0  # 协商已收笔数
    overdue_waived_total = 0      # 减免总额
    overdue_waived_count = 0      # 减免笔数
    
    # 所有逾期账单（period_end < today 且状态不是 waived）
    overdue_bills = RentBill.query.filter(
        RentBill.period_end < today,
        ~RentBill.status.in_(['waived'])
    ).all()
    
    for bill in overdue_bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        balance = bill.total_amount - paid
        
        if bill.status == 'paid':
            # 已结清（说明逾期后收款了）
            if balance == 0:
                # 全款已收 -> 协商已收
                overdue_negotiated_total += bill.total_amount
                overdue_negotiated_count += 1
            else:
                # 部分收款但状态为 paid（异常情况，但保持兼容）
                overdue_negotiated_total += paid
                overdue_negotiated_count += 1
        elif bill.status == 'partial':
            # 部分收款，且已逾期
            if paid > 0:
                # 有部分收款 -> 视为协商
                overdue_negotiated_total += paid
                overdue_negotiated_count += 1
            # 剩余未收部分仍然逾期
            if balance > 0:
                overdue_unpaid_total += balance
                overdue_unpaid_count += 1
        elif bill.status == 'pending':
            # 待收且已逾期 -> 全部逾期未收
            overdue_unpaid_total += bill.total_amount
            overdue_unpaid_count += 1
        elif bill.status == 'waived':
            # 已免（视为减免）
            overdue_waived_total += bill.total_amount
            overdue_waived_count += 1
    
    # 外部账单支出
    external_bills = get_external_bills(start_date, end_date)
    internal_expenses = get_internal_expenses(start_date, end_date)
    
    # 差异
    diff = round(external_bills['total'] - internal_expenses['total'], 2)
    diff_pct = round(diff / internal_expenses['total'] * 100, 1) if internal_expenses['total'] > 0 else 0
    if external_bills['total'] == 0 and internal_expenses['total'] == 0:
        diff_status = 'no_data'
    elif diff >= 0:
        diff_status = 'normal'
    else:
        diff_status = 'warning'
    
    # 房间列表（筛选用）
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    
    # 按楼层分组
    room_bill_map = {}
    for bill in bills:
        rid = bill.room_id
        if rid not in room_bill_map:
            room_bill_map[rid] = {
                'room': bill.room,
                'total_amount': 0,
                'total_balance': 0,
                'bill_count': 0,
                'bills': []
            }
        room_bill_map[rid]['total_amount'] += bill.total_amount
        room_bill_map[rid]['total_balance'] += bill.balance
        room_bill_map[rid]['bill_count'] += 1
        room_bill_map[rid]['bills'].append(bill)
    
    # 计算未收比例
    for rid, data in room_bill_map.items():
        if data['total_amount'] > 0:
            data['unpaid_ratio'] = data['total_balance'] / data['total_amount']
        else:
            data['unpaid_ratio'] = 0
    
    floors = {}
    for rid, data in room_bill_map.items():
        floor = data['room'].floor
        if floor not in floors:
            floors[floor] = []
        floors[floor].append(data)
    
    sorted_floors = sorted(floors.items(), key=lambda x: x[0])
    
    return render_template('billing/overview.html',
                         now=datetime.now(),
                         start_date=start_date,
                         end_date=end_date,
                         period_type=period_type,
                         total_receivable=round(total_receivable, 2),
                         total_received=round(total_received, 2),
                         bill_count=bill_count,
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
                         bills=bills,
                         rooms=rooms,
                         status_filter=status_filter,
                         room_id=room_id,
                         view_mode=view_mode,
                         sorted_floors=sorted_floors)

    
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
    
    # 获取参数
    year = request.form.get('year', type=int)
    month = request.form.get('month', type=int)
    start_str = request.form.get('start_date')
    end_str = request.form.get('end_date')
    period_type = request.form.get('period_type', 'month')
    
    if start_str and end_str:
        # 自定义时间范围：生成该范围内所有月份的账单
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
        
        # 从开始月份到结束月份，逐月生成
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
            
            # 下个月
            if m == 12:
                current = datetime(y + 1, 1, 1).date()
            else:
                current = datetime(y, m + 1, 1).date()
        
        flash(f'已生成 {total_new} 条新账单，更新 {total_updated} 条（{start_str} ~ {end_str}）', 'success')
        return redirect(url_for('billing.overview', period=period_type, start=start_str, end=end_str))
    
    elif year and month:
        # 单月生成
        new_count, updated_count = generate_bills_for_month(year, month, force_update=True)
        flash(f'账单已处理（{year}-{month:02d}）：新增 {new_count} 条，更新 {updated_count} 条', 'success')
        return redirect(url_for('billing.overview', period=period_type, year=year, month=month))
    
    else:
        # 默认：生成当前月份
        today = datetime.now().date()
        new_count, updated_count = generate_bills_for_month(today.year, today.month, force_update=True)
        flash(f'账单已处理（{today.year}-{today.month:02d}）：新增 {new_count} 条，更新 {updated_count} 条', 'success')
        return redirect(url_for('billing.overview', period='month'))


# ========== API：账单详情 ==========

@bp.route('/api/bill/<int:bill_id>')
def api_bill_detail(bill_id):
    bill = RentBill.query.get_or_404(bill_id)
    payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
    paid = sum(p.amount for p in payments)
    
    return jsonify({
        'id': bill.id,
        'room_name': bill.room.name,
        'tenant_name': bill.tenancy.tenant_name if bill.tenancy else '',
        'period_start': bill.period_start.strftime('%Y-%m-%d'),
        'period_end': bill.period_end.strftime('%Y-%m-%d'),
        'bill_month': bill.bill_month,
        # 修复：按租期账单包含 ~ 符号
        'bill_type': '按租期' if '~' in bill.bill_month else '自然月',
        'rent_amount': bill.rent_amount,
        'electricity_amount': bill.electricity_amount,
        'cold_water_amount': bill.cold_water_amount,
        'hot_water_amount': bill.hot_water_amount,
        'public_share_amount': bill.public_share_amount,
        'other_amount': bill.other_amount,
        'total_amount': bill.total_amount,
        'paid_amount': paid,
        'balance': bill.total_amount - paid,
        'status': bill.status,
        'payments': [{
            'date': p.payment_date.strftime('%Y-%m-%d'),
            'amount': p.amount,
            'method': p.payment_method,
            'note': p.note
        } for p in payments],
        'days_overdue': (datetime.now().date() - bill.period_end).days if bill.period_end < datetime.now().date() and bill.status in ['pending', 'partial'] else 0
    })


# ========== API：标记已收 ==========

@bp.route('/api/mark_paid/<int:bill_id>', methods=['POST'])
def api_mark_paid(bill_id):
    bill = RentBill.query.get_or_404(bill_id)
    data = request.get_json()
    amount = data.get('amount')
    if amount is None or amount <= 0:
        return jsonify({'error': '无效金额'}), 400
    
    payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
    paid = sum(p.amount for p in payments)
    balance = bill.total_amount - paid
    
    if amount >= 999999:
        amount = balance
    
    if amount > balance:
        return jsonify({'error': '金额超过余额'}), 400
    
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
    
    return jsonify({'status': 'ok', 'new_status': bill.status})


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

@bp.route('/room/<int:room_id>')
def room_bills(room_id):
    """查看某个房间的账单历史，支持时间范围筛选"""
    room = Room.query.get_or_404(room_id)
    
    # 获取时间范围参数
    start_str = request.args.get('start')
    end_str = request.args.get('end')
    period_type = request.args.get('period', 'month')
    
    if start_str and end_str:
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
        bills = RentBill.query.filter(
            RentBill.room_id == room_id,
            RentBill.period_start >= start_date,
            RentBill.period_start <= end_date
        ).order_by(RentBill.period_start.desc()).all()
    else:
        # 默认显示所有账单
        bills = RentBill.query.filter_by(room_id=room_id).order_by(RentBill.period_start.desc()).all()
        start_date = None
        end_date = None
    
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        bill.paid_amount = sum(p.amount for p in payments)
        bill.balance = bill.total_amount - bill.paid_amount
        if '-' in bill.bill_month and bill.bill_month.count('-') == 2:
            bill.bill_type = 'term'
        else:
            bill.bill_type = 'monthly'
    
    # 获取该房间的租约历史
    tenancies = TenancyRecord.query.filter_by(room_id=room_id).order_by(TenancyRecord.start_date.desc()).all()
    
    # 计算汇总金额（用于顶部显示）
    total_receivable = sum(b.total_amount for b in bills)
    
    return render_template('billing/room_bills.html',
                         room=room,
                         bills=bills,
                         tenancies=tenancies,
                         start_date=start_date,
                         end_date=end_date,
                         total_receivable=round(total_receivable, 2),
                         period_type=period_type,
                         now=datetime.now())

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