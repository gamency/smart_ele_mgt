# utils/billing.py
from models import db, Room, TenancyRecord, RentBill, MeterReading, PublicExpense
from datetime import datetime, timedelta
import calendar
from utils.config_utils import get_cold_water_price, get_hot_water_price


def add_months(date, months):
    year = date.year + (date.month + months - 1) // 12
    month = (date.month + months - 1) % 12 + 1
    day = date.day
    max_day = calendar.monthrange(year, month)[1]
    if day > max_day:
        day = max_day
    return datetime(year, month, day).date()


def get_term_period(tenancy, ref_date=None):
    if ref_date is None:
        ref_date = datetime.now().date()
    start = tenancy.start_date
    if ref_date < start:
        return None, None, None
    months = (ref_date.year - start.year) * 12 + (ref_date.month - start.month)
    if ref_date.day < start.day:
        months -= 1
    period_start = add_months(start, months)
    period_end = add_months(start, months + 1)
    period_label = f"{period_start.strftime('%Y-%m-%d')}~{period_end.strftime('%Y-%m-%d')}"
    return period_start, period_end, period_label


def get_room_usage(room_id, resource_type, start_date, end_date):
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
    effective_start = max(tenancy.start_date, start_date)
    effective_end = min(tenancy.end_date or end_date, end_date)
    if effective_start >= effective_end:
        return 0
    total_days = (end_date - start_date).days + 1
    days_lived = (effective_end - effective_start).days + 1
    return round(tenancy.monthly_rent * days_lived / total_days, 2)


def is_natural_month_bill(bill_month):
    if not bill_month:
        return False
    parts = bill_month.split('-')
    if len(parts) != 2:
        return False
    try:
        year = int(parts[0])
        month = int(parts[1])
        return 1 <= month <= 12 and 2000 <= year <= 2100
    except ValueError:
        return False


def cleanup_old_bills(tenancy):
    if tenancy.billing_mode != 'term':
        return 0
    all_bills = RentBill.query.filter_by(tenancy_id=tenancy.id).all()
    old_bills = [b for b in all_bills if is_natural_month_bill(b.bill_month)]
    for bill in old_bills:
        db.session.delete(bill)
    db.session.commit()
    return len(old_bills)


def generate_bill_for_tenancy(tenancy, year=None, month=None, ref_date=None, force_update=True):
    # 确定周期
    if tenancy.billing_mode == 'term':
        if ref_date is None:
            ref_date = datetime.now().date()
        period_start, period_end, period_label = get_term_period(tenancy, ref_date)
        if period_start is None:
            return None
        bill_month = period_label
        start_date = period_start
        end_date = period_end
    else:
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

    if tenancy.end_date and tenancy.end_date < start_date:
        return None
    if tenancy.start_date > end_date:
        return None

    # ★★★ 核心修复：只用 room_id + bill_month 查找（不依赖 tenancy_id） ★★★
    existing = RentBill.query.filter_by(
        room_id=tenancy.room_id,
        bill_month=bill_month
    ).first()

    if existing and existing.status == 'paid' and not force_update:
        return existing

    room = tenancy.room
    rent_amount = calculate_rent_prorated(tenancy, start_date, end_date)
    electricity_usage = get_room_electricity(room.id, start_date, end_date)
    cold_water_usage = get_room_cold_water(room.id, start_date, end_date)
    hot_water_usage = get_room_hot_water(room.id, start_date, end_date)

    electricity_price = room.price_per_kwh if room.price_per_kwh else 1.0
    cold_water_price = get_cold_water_price()
    hot_water_price = get_hot_water_price()

    electricity_amount = round(electricity_usage * electricity_price, 2)
    cold_water_amount = round(cold_water_usage * cold_water_price, 2)
    hot_water_amount = round(hot_water_usage * hot_water_price, 2)
    public_share = get_public_share(room.id, start_date, end_date)

    total_amount = round(rent_amount + electricity_amount + cold_water_amount +
                         hot_water_amount + public_share, 2)

    if existing:
        # ★ 更新已有账单 ★
        existing.tenancy_id = tenancy.id
        existing.period_start = start_date
        existing.period_end = end_date
        existing.rent_amount = rent_amount
        existing.electricity_amount = electricity_amount
        existing.cold_water_amount = cold_water_amount
        existing.hot_water_amount = hot_water_amount
        existing.public_share_amount = public_share
        existing.total_amount = total_amount
        existing.updated_at = datetime.now()
        if existing.status != 'paid':
            existing.status = 'pending'
        db.session.commit()
        return existing
    else:
        # ★ 新建账单 ★
        bill = RentBill(
            room_id=tenancy.room_id,
            tenancy_id=tenancy.id,
            bill_month=bill_month,
            period_start=start_date,
            period_end=end_date,
            rent_amount=rent_amount,
            electricity_amount=electricity_amount,
            cold_water_amount=cold_water_amount,
            hot_water_amount=hot_water_amount,
            public_share_amount=public_share,
            other_amount=0,
            total_amount=total_amount,
            status='pending'
        )
        db.session.add(bill)
        db.session.commit()
        return bill


def generate_all_term_bills(tenancy, force_update=True, cleanup=True):
    if tenancy.billing_mode != 'term':
        return 0, 0

    new_count = 0
    updated_count = 0

    if cleanup:
        deleted = cleanup_old_bills(tenancy)
        if deleted > 0:
            print(f"清理了 {deleted} 条旧账单 (租约ID: {tenancy.id})")

    current_ref = tenancy.start_date
    today = datetime.now().date()
    processed = set()
    max_cycles = 60
    cycles = 0

    while current_ref <= today and cycles < max_cycles:
        cycles += 1
        period_start, period_end, period_label = get_term_period(tenancy, current_ref)
        if period_start is None:
            break

        if period_label in processed:
            current_ref = add_months(current_ref, 1)
            continue
        processed.add(period_label)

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
    tenancies = TenancyRecord.query.filter_by(status='active').all()
    new_count = 0
    updated_count = 0

    for tenancy in tenancies:
        if tenancy.billing_mode == 'term':
            n, u = generate_all_term_bills(tenancy, force_update=force_update, cleanup=True)
            new_count += n
            updated_count += u
        else:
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

# utils/billing.py

def generate_initial_bill(tenancy, start_date):
    """
    生成首月账单（仅含租金）
    签约时收取首月租金（满月，不按天折算）
    """
    room = tenancy.room
    
    # 首月周期：签约日 ~ 下一个交租日前一天
    collection_day = tenancy.collection_day or start_date.day
    
    # 计算下一个交租日
    if start_date.month == 12:
        next_collection = datetime(start_date.year + 1, 1, collection_day).date()
    else:
        next_collection = datetime(start_date.year, start_date.month + 1, collection_day).date()
    
    period_end = next_collection - timedelta(days=1)
    period_start = start_date
    
    # 首月租金：整月租金（满交）
    rent_amount = tenancy.monthly_rent
    
    # 检查是否已存在首月账单
    existing = RentBill.query.filter_by(
        room_id=room.id,
        tenancy_id=tenancy.id,
        bill_month=start_date.strftime('%Y-%m')
    ).first()
    
    if existing:
        # 如果已存在，更新租金（防重复创建）
        existing.rent_amount = rent_amount
        existing.total_amount = rent_amount
        existing.period_start = period_start
        existing.period_end = period_end
        existing.rent_note = f'首月租金 ({period_start.strftime("%m/%d")}~{period_end.strftime("%m/%d")})'
        existing.updated_at = datetime.now()
        db.session.commit()
        return existing
    
    bill = RentBill(
        room_id=room.id,
        tenancy_id=tenancy.id,
        bill_month=start_date.strftime('%Y-%m'),
        period_start=period_start,
        period_end=period_end,
        rent_amount=rent_amount,
        electricity_amount=0,
        cold_water_amount=0,
        hot_water_amount=0,
        public_share_amount=0,
        other_amount=0,
        total_amount=rent_amount,
        status='paid',  # 首月租金已收，直接标记为已收
        rent_note=f'首月租金 ({period_start.strftime("%m/%d")}~{period_end.strftime("%m/%d")})'
    )
    db.session.add(bill)
    db.session.commit()
    return bill