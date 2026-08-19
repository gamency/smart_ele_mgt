# utils/assistant_tools.py
"""
智能体工具函数 - 用于查询实时数据
"""

from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading
from datetime import datetime, timedelta
from utils.config_utils import get_cold_water_price, get_hot_water_price


# ============================================================
# 工具函数定义
# ============================================================

TOOLS = [
    {
        "name": "get_room_bills",
        "description": "查询指定房间在指定月份的账单，返回应收金额、已收金额、余额和状态。如果用户问'这个月账单'、'要交多少钱'、'欠费多少'，使用此工具。",
        "parameters": {
            "room_name": {"type": "string", "description": "房间名称，如'205'、'301'"},
            "month": {"type": "string", "description": "月份，格式YYYY-MM，默认当前月份"}
        },
        "required": ["room_name"]
    },
    {
        "name": "get_room_tenancy",
        "description": "查询指定房间的租约信息，包括租客、月租金、租期、押金。如果用户问'谁租的'、'租金多少'、'押金多少'，优先查Wiki，但需要确认时用此工具。",
        "parameters": {
            "room_name": {"type": "string", "description": "房间名称，如'205'"}
        },
        "required": ["room_name"]
    },
    {
        "name": "get_room_usage",
        "description": "查询指定房间在指定月份的水电用量。如果用户问'用了多少度电'、'水用了多少吨'，使用此工具。",
        "parameters": {
            "room_name": {"type": "string", "description": "房间名称"},
            "month": {"type": "string", "description": "月份，格式YYYY-MM，默认当前月份"}
        },
        "required": ["room_name"]
    },
    {
        "name": "get_overdue_rooms",
        "description": "查询所有逾期未缴账单的房间列表。如果用户问'哪些房间逾期了'、'谁没交钱'，使用此工具。",
        "parameters": {}
    },
    {
        "name": "get_overview_stats",
        "description": "获取整栋楼的整体统计数据，包括总应收、总实收、逾期账单数、出租率等。如果用户问'这个月收了多少'、'整体情况'，使用此工具。",
        "parameters": {
            "month": {"type": "string", "description": "月份，格式YYYY-MM，默认当前月份"}
        }
    },
    {
        "name": "get_public_usage",
        "description": "查询公共用电的用量和费用。如果用户问'公共用电用了多少'，使用此工具。",
        "parameters": {
            "month": {"type": "string", "description": "月份，格式YYYY-MM，默认当前月份"}
        }
    },
    {
        "name": "get_repair_records",
        "description": "查询设备维修记录。如果用户问'电梯修过吗'、'最近维修了什么'，使用此工具。",
        "parameters": {
            "device_type": {"type": "string", "description": "设备类型，如'电梯'、'空气能'、'太阳能'，可选"}
        }
    }
]


# ============================================================
# 工具函数实现
# ============================================================

def get_room_bills(room_name, month=None):
    """查询房间账单"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    room = Room.query.filter_by(name=room_name).first()
    if not room:
        return {"error": f"未找到房间 {room_name}"}
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    bills = RentBill.query.filter(
        RentBill.room_id == room.id,
        RentBill.period_end >= start_date,
        RentBill.period_end < end_date
    ).all()
    
    if not bills:
        return {
            "room": room_name,
            "month": month,
            "message": f"{room_name} 在 {month} 暂无账单",
            "bills": []
        }
    
    result = []
    total_amount = 0
    total_paid = 0
    for bill in bills:
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        total_amount += bill.total_amount
        total_paid += paid
        result.append({
            "period": f"{bill.period_start}~{bill.period_end}",
            "rent": bill.rent_amount,
            "electricity": bill.electricity_amount,
            "water": bill.cold_water_amount + bill.hot_water_amount,
            "total": bill.total_amount,
            "paid": round(paid, 2),
            "balance": round(bill.total_amount - paid, 2),
            "status": bill.status
        })
    
    return {
        "room": room_name,
        "month": month,
        "bills": result,
        "summary": {
            "total_amount": round(total_amount, 2),
            "total_paid": round(total_paid, 2),
            "total_balance": round(total_amount - total_paid, 2)
        }
    }


def get_room_tenancy(room_name):
    """查询房间租约"""
    room = Room.query.filter_by(name=room_name).first()
    if not room:
        return {"error": f"未找到房间 {room_name}"}
    
    tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
    if not tenancy:
        return {"room": room_name, "status": "空置", "message": f"{room_name} 暂无活跃租约"}
    
    return {
        "room": room_name,
        "tenant": tenancy.tenant_name,
        "start_date": tenancy.start_date.strftime('%Y-%m-%d'),
        "end_date": tenancy.end_date.strftime('%Y-%m-%d') if tenancy.end_date else "进行中",
        "monthly_rent": tenancy.monthly_rent,
        "deposit": tenancy.deposit,
        "billing_mode": "按租期" if tenancy.billing_mode == 'term' else "自然月",
        "status": "活跃"
    }


def get_room_usage(room_name, month=None):
    """查询水电用量"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    room = Room.query.filter_by(name=room_name).first()
    if not room:
        return {"error": f"未找到房间 {room_name}"}
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    # 电表
    electric = MeterReading.query.filter(
        MeterReading.room_id == room.id,
        MeterReading.resource_type == 'electric',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    # 冷水
    cold = MeterReading.query.filter(
        MeterReading.room_id == room.id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    # 热水
    hot = MeterReading.query.filter(
        MeterReading.room_id == room.id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    electric_usage = round(electric[-1].reading_value - electric[0].reading_value, 2) if len(electric) >= 2 else 0
    cold_usage = round(cold[-1].reading_value - cold[0].reading_value, 2) if len(cold) >= 2 else 0
    hot_usage = round(hot[-1].reading_value - hot[0].reading_value, 2) if len(hot) >= 2 else 0
    
    return {
        "room": room_name,
        "month": month,
        "electric": {
            "usage": electric_usage,
            "unit": "度",
            "price": room.price_per_kwh,
            "cost": round(electric_usage * room.price_per_kwh, 2)
        },
        "cold_water": {
            "usage": cold_usage,
            "unit": "吨",
            "price": cold_price,
            "cost": round(cold_usage * cold_price, 2)
        },
        "hot_water": {
            "usage": hot_usage,
            "unit": "吨",
            "price": hot_price,
            "cost": round(hot_usage * hot_price, 2)
        },
        "total_cost": round(electric_usage * room.price_per_kwh + cold_usage * cold_price + hot_usage * hot_price, 2)
    }


def get_overdue_rooms():
    """查询逾期房间"""
    today = datetime.now().date()
    overdue_bills = RentBill.query.filter(
        RentBill.period_end < today,
        RentBill.status.in_(['pending', 'partial'])
    ).all()
    
    result = {}
    for bill in overdue_bills:
        room_name = bill.room.name if bill.room else f"房间{bill.room_id}"
        payments = PaymentRecord.query.filter_by(bill_id=bill.id).all()
        paid = sum(p.amount for p in payments)
        balance = bill.total_amount - paid
        if room_name not in result:
            result[room_name] = []
        result[room_name].append({
            "period": f"{bill.period_start}~{bill.period_end}",
            "balance": round(balance, 2),
            "days_overdue": (today - bill.period_end).days
        })
    
    return {
        "count": len(result),
        "rooms": result,
        "total_overdue_amount": round(sum(
            sum(item["balance"] for item in items) for items in result.values()
        ), 2)
    }


def get_overview_stats(month=None):
    """获取整体统计"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    bills = RentBill.query.filter(
        RentBill.period_end >= start_date,
        RentBill.period_end < end_date
    ).all()
    
    total_amount = sum(b.total_amount for b in bills)
    total_paid = 0
    for b in bills:
        payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
        total_paid += sum(p.amount for p in payments)
    
    active_tenancies = TenancyRecord.query.filter_by(status='active').count()
    total_rooms = Room.query.filter_by(status='active').count()
    
    today = datetime.now().date()
    overdue = RentBill.query.filter(
        RentBill.period_end < today,
        RentBill.status.in_(['pending', 'partial'])
    ).count()
    
    return {
        "month": month,
        "total_receivable": round(total_amount, 2),
        "total_paid": round(total_paid, 2),
        "total_balance": round(total_amount - total_paid, 2),
        "bill_count": len(bills),
        "active_tenancies": active_tenancies,
        "total_rooms": total_rooms,
        "occupancy_rate": round(active_tenancies / total_rooms * 100, 1) if total_rooms > 0 else 0,
        "overdue_count": overdue,
        "collection_rate": round(total_paid / total_amount * 100, 1) if total_amount > 0 else 0
    }


def get_public_usage(month=None):
    """查询公共用电"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    # 找公共用电房间
    public_rooms = Room.query.filter_by(room_type='公共用电', status='active').all()
    
    result = []
    total_usage = 0
    total_cost = 0
    for room in public_rooms:
        readings = MeterReading.query.filter(
            MeterReading.room_id == room.id,
            MeterReading.resource_type == 'electric',
            MeterReading.reading_date >= start_date,
            MeterReading.reading_date < end_date
        ).order_by(MeterReading.reading_date.asc()).all()
        
        if len(readings) >= 2:
            usage = readings[-1].reading_value - readings[0].reading_value
            cost = usage * room.price_per_kwh
            total_usage += usage
            total_cost += cost
            result.append({
                "room": room.name,
                "usage": round(usage, 2),
                "cost": round(cost, 2)
            })
    
    return {
        "month": month,
        "total_usage": round(total_usage, 2),
        "total_cost": round(total_cost, 2),
        "rooms": result
    }


def get_repair_records(device_type=None):
    """查询维修记录"""
    from models import RepairExpense
    
    query = RepairExpense.query
    if device_type:
        query = query.filter(RepairExpense.repair_item.contains(device_type))
    
    records = query.order_by(RepairExpense.repair_date.desc()).limit(20).all()
    
    result = []
    for r in records:
        result.append({
            "item": r.repair_item,
            "amount": r.amount,
            "date": r.repair_date.strftime('%Y-%m-%d'),
            "cost_owner": "房东" if r.cost_owner == 'landlord' else "租客",
            "person": r.repair_person,
            "note": r.note
        })
    
    return {
        "count": len(result),
        "records": result
    }


# ============================================================
# 工具函数注册表
# ============================================================

TOOL_FUNCTIONS = {
    "get_room_bills": get_room_bills,
    "get_room_tenancy": get_room_tenancy,
    "get_room_usage": get_room_usage,
    "get_overdue_rooms": get_overdue_rooms,
    "get_overview_stats": get_overview_stats,
    "get_public_usage": get_public_usage,
    "get_repair_records": get_repair_records,
}


def execute_tool(tool_name, **kwargs):
    """执行工具函数"""
    func = TOOL_FUNCTIONS.get(tool_name)
    if not func:
        return {"error": f"未知工具: {tool_name}"}
    return func(**kwargs)