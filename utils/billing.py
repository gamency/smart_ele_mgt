# utils/billing.py
from models import db, Room, TenancyRecord, RentBill, MeterReading, PublicExpense
from datetime import datetime, timedelta
import calendar
from utils.config_utils import get_cold_water_price, get_hot_water_price


# ========== 日期辅助函数 ==========

def add_months(date, months):
    """将日期增加指定月数"""
    year = date.year + (date.month + months - 1) // 12
    month = (date.month + months - 1) % 12 + 1
    day = date.day
    max_day = calendar.monthrange(year, month)[1]
    if day > max_day:
        day = max_day
    return datetime(year, month, day).date()


def get_term_period(tenancy, reference_date=None):
    """
    计算按租期模式下，reference_date 所在的账单周期
    返回 (period_start, period_end, period_label)
    
    周期规则：从租约开始日到下个交租日当天（含当天）
    例：6.22 ~ 7.22，7.22 ~ 8.22
    """
    if reference_date is None:
        reference_date = datetime.now().date()
    
    start = tenancy.start_date
    if reference_date < start:
        return None, None, None
    
    months = (reference_date.year - start.year) * 12 + (reference_date.month - start.month)
    if reference_date.day < start.day:
        months -= 1
    
    period_start = add_months(start, months)
    # 核心修改：周期结束于下一个交租日当天，不减1天
    period_end = add_months(start, months + 1)
    period_label = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
    
    return period_start, period_end, period_label


def get_next_term_period(tenancy, current_period_start):
    """获取下一个租期周期"""
    period_start = add_months(current_period_start, 1)
    period_end = add_months(current_period_start, 2)
    period_label = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
    return period_start, period_end, period_label


# ========== 用量计算 ==========

def get_room_usage(room_id, resource_type, start_date, end_date):
    """获取某个房间在指定时间段内的用量"""
    readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == resource_type,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc()).all()

    if len(readings) < 2:
        return 0
    total = readings[-1].reading_value - readings[0].reading_value
    return max(0, total)


def get_room_electricity(room_id, start_date, end_date):
    return get_room_usage(room_id, 'electric', start_date, end_date)


def get_room_cold_water(room_id, start_date, end_date):
    return get_room_usage(room_id, 'cold_water', start_date, end_date)


def get_room_hot_water(room_id, start_date, end_date):
    return get_room_usage(room_id, 'hot_water', start_date, end_date)


def get_public_share(room_id, start_date, end_date):
    """获取公共分摊金额（按活跃租户数平摊）"""
    active_tenants = TenancyRecord.query.filter(
        TenancyRecord.status == 'active',
        TenancyRecord.start_date <= end_date,
        db.or_(
            TenancyRecord.end_date.is_(None),
            TenancyRecord.end_date >= start_date
        )
    ).count()

    if active_tenants == 0:
        return 0

    from sqlalchemy import inspect
    inspector = inspect(db.engine)
    has_is_shareable = 'is_shareable' in [c['name'] for c in inspector.get_columns('public_expenses')]

    if has_is_shareable:
        shareable_expenses = PublicExpense.query.filter(
            PublicExpense.expense_date >= start_date,
            PublicExpense.expense_date <= end_date,
            PublicExpense.is_shareable == True
        ).all()
    else:
        shareable_expenses = PublicExpense.query.filter(
            PublicExpense.expense_date >= start_date,
            PublicExpense.expense_date <= end_date
        ).all()

    total_expense = sum(e.amount for e in shareable_expenses)
    return round(total_expense / active_tenants, 2) if active_tenants > 0 else 0


def calculate_rent_prorated(tenancy, start_date, end_date):
    """按天折算租金"""
    effective_start = max(tenancy.start_date, start_date)
    effective_end = min(tenancy.end_date or end_date, end_date)

    if effective_start >= effective_end:
        return 0

    total_days = (end_date - start_date).days + 1
    days_lived = (effective_end - effective_start).days + 1

    return round(tenancy.monthly_rent * days_lived / total_days, 2)


# ========== 清理旧账单 ==========

def cleanup_old_bills(tenancy):
    """
    清除按租期租约下所有自然月格式的旧账单
    匹配格式：2026-06、2026-07 等
    """
    if tenancy.billing_mode != 'term':
        return 0
    
    # 匹配自然月格式的 bill_month（如 2026-06）
    old_bills = RentBill.query.filter(
        RentBill.tenancy_id == tenancy.id,
        RentBill.bill_month.op('regexp')('^[0-9]{4}-[0-9]{2}$')
    ).all()
    
    for bill in old_bills:
        db.session.delete(bill)
    
    db.session.commit()
    return len(old_bills)


# ========== 账单生成核心 ==========

def generate_bill_for_tenancy(tenancy, year=None, month=None, ref_date=None, force_update=False):
    """
    为单个租约生成或更新账单
    
    自然月模式：year, month 指定月份
    按租期模式：ref_date 指定参考日期，生成该日期所在的周期
    """
    if tenancy.billing_mode == 'term':
        if ref_date is None:
            ref_date = datetime.now().date()
        period_start, period_end, period_label = get_term_period(tenancy, ref_date)
        
        if period_start is None:
            return None
        
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=period_label
        ).first()
        
        if existing and not force_update:
            return existing
        
        bill_month = period_label
        start_date = period_start
        end_date = period_end
        
    else:
        # 自然月模式
        if not year or not month:
            today = datetime.now().date()
            year = today.year
            month = today.month
        
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)
        
        bill_month = f"{year}-{month:02d}"
        
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=bill_month
        ).first()
        
        if existing and not force_update:
            return existing
    
    # 检查租约是否覆盖该周期
    if tenancy.end_date and tenancy.end_date < start_date:
        return None
    if tenancy.start_date > end_date:
        return None
    
    room = tenancy.room
    
    # 计算各项费用
    rent_amount = calculate_rent_prorated(tenancy, start_date, end_date)
    electricity_usage = get_room_electricity(room.id, start_date, end_date)
    cold_water_usage = get_room_cold_water(room.id, start_date, end_date)
    hot_water_usage = get_room_hot_water(room.id, start_date, end_date)
    
    electricity_price = room.price_per_kwh if room.price_per_kwh else 1.0
    cold_water_price = get_cold_water_price()
    hot_water_price = get_hot_water_price()
    
    electricity_amount_cost = round(electricity_usage * electricity_price, 2)
    cold_water_amount_cost = round(cold_water_usage * cold_water_price, 2)
    hot_water_amount_cost = round(hot_water_usage * hot_water_price, 2)
    public_share_amount = get_public_share(room.id, start_date, end_date)
    
    total_amount = round(rent_amount + electricity_amount_cost + cold_water_amount_cost +
                         hot_water_amount_cost + public_share_amount, 2)
    
    if existing:
        # 更新已有账单
        existing.rent_amount = rent_amount
        existing.electricity_amount = electricity_amount_cost
        existing.cold_water_amount = cold_water_amount_cost
        existing.hot_water_amount = hot_water_amount_cost
        existing.public_share_amount = public_share_amount
        existing.total_amount = total_amount
        existing.period_start = start_date
        existing.period_end = end_date
        existing.updated_at = datetime.now()
        db.session.commit()
        return existing
    else:
        # 创建新账单
        bill = RentBill(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=bill_month,
            period_start=start_date,
            period_end=end_date,
            rent_amount=rent_amount,
            electricity_amount=electricity_amount_cost,
            cold_water_amount=cold_water_amount_cost,
            hot_water_amount=hot_water_amount_cost,
            public_share_amount=public_share_amount,
            other_amount=0,
            total_amount=total_amount,
            status='pending'
        )
        db.session.add(bill)
        return bill


def generate_all_term_bills(tenancy, force_update=True, cleanup=True):
    """
    为按租期租约补全所有未生成的历史周期账单
    从租约开始日期到当前日期，逐月生成
    """
    if tenancy.billing_mode != 'term':
        return 0, 0
    
    new_count = 0
    updated_count = 0
    
    # 清理旧的错误账单
    if cleanup:
        deleted = cleanup_old_bills(tenancy)
        if deleted > 0:
            print(f"已清理 {deleted} 条旧账单 (租约ID: {tenancy.id})")
    
    # 从租约开始日期开始，逐月生成
    current_ref = tenancy.start_date
    today = datetime.now().date()
    
    while current_ref <= today:
        period_start, period_end, period_label = get_term_period(tenancy, current_ref)
        if period_start is None:
            break
        
        # 检查该周期账单是否存在
        existing = RentBill.query.filter_by(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=period_label
        ).first()
        
        if existing and not force_update:
            current_ref = add_months(current_ref, 1)
            continue
        
        # 生成账单
        bill = generate_bill_for_tenancy(
            tenancy, 
            ref_date=current_ref, 
            force_update=force_update
        )
        if bill:
            if bill.id and bill.updated_at:
                updated_count += 1
            else:
                new_count += 1
        
        current_ref = add_months(current_ref, 1)
    
    db.session.commit()
    return new_count, updated_count


def generate_bills_for_month(year=None, month=None, force_update=True):
    """
    为所有活跃租约生成账单
    
    自然月模式：生成指定月份的账单
    按租期模式：补全所有历史周期账单（从租约开始到当前）
    """
    tenancies = TenancyRecord.query.filter_by(status='active').all()
    
    new_count = 0
    updated_count = 0
    
    for tenancy in tenancies:
        if tenancy.billing_mode == 'term':
            # 按租期：补全所有历史周期账单
            n, u = generate_all_term_bills(tenancy, force_update=force_update, cleanup=True)
            new_count += n
            updated_count += u
        else:
            # 自然月模式
            if not year or not month:
                today = datetime.now().date()
                year = today.year
                month = today.month
            bill = generate_bill_for_tenancy(tenancy, year, month, force_update=force_update)
            if bill:
                if bill.id and bill.updated_at:
                    updated_count += 1
                else:
                    new_count += 1
    
    db.session.commit()
    return new_count, updated_count