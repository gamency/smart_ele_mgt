# utils/wiki_sync.py
"""
LLM Wiki 同步模块
负责在系统数据变更时自动更新知识库页面
"""
import os
import json
from datetime import datetime
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading, RepairExpense
from utils.config_utils import get_cold_water_price, get_hot_water_price

WIKI_ROOT = 'wiki'

def ensure_wiki_dir():
    """确保 Wiki 目录存在"""
    dirs = [
        WIKI_ROOT,
        os.path.join(WIKI_ROOT, '房屋结构'),
        os.path.join(WIKI_ROOT, '租约'),
        os.path.join(WIKI_ROOT, '财务'),
        os.path.join(WIKI_ROOT, '设备'),
        os.path.join(WIKI_ROOT, '用量'),
    ]
    for d in dirs:
        os.makedirs(d, exist_ok=True)


def write_wiki_page(path, content):
    """写入 Wiki 页面"""
    ensure_wiki_dir()
    full_path = os.path.join(WIKI_ROOT, path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, 'w', encoding='utf-8') as f:
        f.write(content)


def read_wiki_page(path):
    """读取 Wiki 页面"""
    full_path = os.path.join(WIKI_ROOT, path)
    if os.path.exists(full_path):
        with open(full_path, 'r', encoding='utf-8') as f:
            return f.read()
    return None


# ============================================================
# 1. 生成/更新房间页面
# ============================================================
def sync_room_page(room_id):
    """同步房间页面"""
    room = Room.query.get(room_id)
    if not room:
        return
    
    # 获取当前租约
    tenancy = TenancyRecord.query.filter_by(room_id=room_id, status='active').first()
    
    # 获取最近账单
    recent_bill = RentBill.query.filter_by(room_id=room_id).order_by(
        RentBill.period_start.desc()
    ).first()
    
    # 获取最近用电
    electric_readings = MeterReading.query.filter_by(
        room_id=room_id, resource_type='electric'
    ).order_by(MeterReading.reading_date.desc()).limit(2).all()
    
    content = f"""# 房间-{room.name}

## 基本信息
| 属性 | 值 |
|------|-----|
| 房间名称 | {room.name} |
| 楼层 | {room.floor} 层 |
| 房间类型 | {room.room_type} |
| 状态 | {room.status} |
| 电价 | ¥{room.price_per_kwh}/度 |

## 当前租约
"""
    if tenancy:
        content += f"""
| 属性 | 值 |
|------|-----|
| 租客 | {tenancy.tenant_name or '未填写'} |
| 开始日期 | {tenancy.start_date} |
| 结束日期 | {tenancy.end_date or '进行中'} |
| 月租金 | ¥{tenancy.monthly_rent} |
| 押金 | ¥{tenancy.deposit or 0} |
| 出账模式 | {'按租期' if tenancy.billing_mode == 'term' else '自然月'} |
"""
    else:
        content += "\n当前无活跃租约，房间为空置状态。\n"

    content += f"""
## 最近账单
"""
    if recent_bill:
        content += f"""
| 属性 | 值 |
|------|-----|
| 账单周期 | {recent_bill.period_start} ~ {recent_bill.period_end} |
| 应收金额 | ¥{recent_bill.total_amount} |
| 状态 | {recent_bill.status} |
"""
    else:
        content += "\n暂无账单记录。\n"

    content += f"""
## 最近用电
"""
    if len(electric_readings) >= 2:
        usage = round(electric_readings[0].reading_value - electric_readings[1].reading_value, 2)
        content += f"""
| 属性 | 值 |
|------|-----|
| 最近读数 | {electric_readings[0].reading_value} 度 |
| 上次读数 | {electric_readings[1].reading_value} 度 |
| 最近用量 | {usage} 度 |
| 最近读数日期 | {electric_readings[0].reading_date} |
"""
    else:
        content += "\n暂无用电数据。\n"

    content += f"""
---
*页面由系统自动生成，最后更新于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
    
    path = f"房屋结构/房间-{room.name}.md"
    write_wiki_page(path, content)
    return path


# ============================================================
# 2. 生成/更新租约页面
# ============================================================
def sync_tenancy_page(tenancy_id):
    """同步租约页面"""
    tenancy = TenancyRecord.query.get(tenancy_id)
    if not tenancy:
        return
    
    room = tenancy.room
    
    # 获取该租约的所有账单
    bills = RentBill.query.filter_by(tenancy_id=tenancy_id).order_by(
        RentBill.period_start.asc()
    ).all()
    
    # 获取付款记录
    payments = PaymentRecord.query.filter_by(tenancy_id=tenancy_id).all()
    total_paid = sum(p.amount for p in payments)
    total_receivable = sum(b.total_amount for b in bills)
    
    content = f"""# 租约-{room.name}-{tenancy.tenant_name or '未命名'}

## 租约基本信息
| 属性 | 值 |
|------|-----|
| 房间 | {room.name} |
| 租客 | {tenancy.tenant_name or '未填写'} |
| 联系电话 | {tenancy.tenant_phone or '未填写'} |
| 开始日期 | {tenancy.start_date} |
| 结束日期 | {tenancy.end_date or '进行中'} |
| 月租金 | ¥{tenancy.monthly_rent} |
| 押金 | ¥{tenancy.deposit or 0} |
| 出账模式 | {'按租期' if tenancy.billing_mode == 'term' else '自然月'} |
| 交租日 | 每月 {tenancy.collection_day} 号 |
| 状态 | {tenancy.status} |

## 财务汇总
| 属性 | 值 |
|------|-----|
| 总应收 | ¥{total_receivable} |
| 总已收 | ¥{total_paid} |
| 余额 | ¥{round(total_receivable - total_paid, 2)} |
| 账单数量 | {len(bills)} 笔 |

## 账单明细
| 周期 | 房租 | 电费 | 水费 | 合计 | 状态 |
|------|------|------|------|------|------|
"""
    for b in bills:
        water = b.cold_water_amount + b.hot_water_amount
        content += f"| {b.period_start}~{b.period_end} | ¥{b.rent_amount} | ¥{b.electricity_amount} | ¥{water} | ¥{b.total_amount} | {b.status} |\n"

    content += f"""
---
*页面由系统自动生成，最后更新于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
    
    path = f"租约/租约-{room.name}-{tenancy.tenant_name or '未命名'}.md"
    write_wiki_page(path, content)
    return path


# ============================================================
# 3. 生成/更新账单页面
# ============================================================
def sync_bill_page(bill_id):
    """同步账单页面"""
    bill = RentBill.query.get(bill_id)
    if not bill:
        return
    
    room = bill.room
    tenancy = bill.tenancy
    
    payments = PaymentRecord.query.filter_by(bill_id=bill_id).all()
    total_paid = sum(p.amount for p in payments)
    
    content = f"""# 账单-{room.name}-{bill.period_start.strftime('%Y-%m')}

## 账单基本信息
| 属性 | 值 |
|------|-----|
| 房间 | {room.name} |
| 租客 | {tenancy.tenant_name if tenancy else '无'} |
| 账单周期 | {bill.period_start} ~ {bill.period_end} |
| 账单月份 | {bill.bill_month} |
| 状态 | {bill.status} |

## 费用明细
| 项目 | 金额 |
|------|------|
| 房租 | ¥{bill.rent_amount} |
| 电费 | ¥{bill.electricity_amount} |
| 冷水费 | ¥{bill.cold_water_amount} |
| 热水费 | ¥{bill.hot_water_amount} |
| 公共分摊 | ¥{bill.public_share_amount} |
| 其他 | ¥{bill.other_amount} |
| **合计** | **¥{bill.total_amount}** |

## 收款记录
| 日期 | 金额 | 方式 | 备注 |
|------|------|------|------|
"""
    if payments:
        for p in payments:
            content += f"| {p.payment_date} | ¥{p.amount} | {p.payment_method or '手动'} | {p.note or ''} |\n"
    else:
        content += "| 暂无 | — | — | — |\n"

    content += f"""
## 支付状态
| 属性 | 值 |
|------|-----|
| 已收金额 | ¥{total_paid} |
| 剩余金额 | ¥{bill.total_amount - total_paid} |

---
*页面由系统自动生成，最后更新于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
    
    path = f"财务/账单-{room.name}-{bill.period_start.strftime('%Y-%m')}.md"
    write_wiki_page(path, content)
    return path


# ============================================================
# 4. 生成/更新用量页面
# ============================================================
def sync_usage_page(room_id, month=None):
    """同步用量页面"""
    room = Room.query.get(room_id)
    if not room:
        return
    
    if not month:
        month = datetime.now().strftime('%Y-%m')
    
    year, month_num = map(int, month.split('-'))
    start_date = datetime(year, month_num, 1).date()
    if month_num == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month_num + 1, 1).date()
    
    # 电表
    electric = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'electric',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    # 冷水
    cold = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'cold_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    # 热水
    hot = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'hot_water',
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date < end_date
    ).order_by(MeterReading.reading_date.asc()).all()
    
    electric_usage = round(electric[-1].reading_value - electric[0].reading_value, 2) if len(electric) >= 2 else 0
    cold_usage = round(cold[-1].reading_value - cold[0].reading_value, 2) if len(cold) >= 2 else 0
    hot_usage = round(hot[-1].reading_value - hot[0].reading_value, 2) if len(hot) >= 2 else 0
    
    cold_price = get_cold_water_price()
    hot_price = get_hot_water_price()
    
    content = f"""# 用量-{room.name}-{month}

## {room.name} 房间 {month} 用量报告

| 资源类型 | 起始读数 | 结束读数 | 用量 | 单价 | 费用 |
|----------|----------|----------|------|------|------|
| 电 | {electric[0].reading_value if electric else '-'} | {electric[-1].reading_value if electric else '-'} | {electric_usage} 度 | ¥{room.price_per_kwh}/度 | ¥{round(electric_usage * room.price_per_kwh, 2)} |
| 冷水 | {cold[0].reading_value if cold else '-'} | {cold[-1].reading_value if cold else '-'} | {cold_usage} 吨 | ¥{cold_price}/吨 | ¥{round(cold_usage * cold_price, 2)} |
| 热水 | {hot[0].reading_value if hot else '-'} | {hot[-1].reading_value if hot else '-'} | {hot_usage} 吨 | ¥{hot_price}/吨 | ¥{round(hot_usage * hot_price, 2)} |

## 读数明细

### 电表
| 日期 | 读数 |
|------|------|
"""
    for r in electric:
        content += f"| {r.reading_date} | {r.reading_value} |\n"
    
    content += f"""
### 冷水表
| 日期 | 读数 |
|------|------|
"""
    for r in cold:
        content += f"| {r.reading_date} | {r.reading_value} |\n"
    
    content += f"""
### 热水表
| 日期 | 读数 |
|------|------|
"""
    for r in hot:
        content += f"| {r.reading_date} | {r.reading_value} |\n"

    content += f"""
---
*页面由系统自动生成，最后更新于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
    
    path = f"用量/用量-{room.name}-{month}.md"
    write_wiki_page(path, content)
    return path


# ============================================================
# 5. 生成/更新首页
# ============================================================
def sync_index_page():
    """同步知识库首页"""
    rooms = Room.query.filter_by(status='active').all()
    active_tenancies = TenancyRecord.query.filter_by(status='active').all()
    today = datetime.now().date()
    month_start = today.replace(day=1)
    
    # 本月账单
    monthly_bills = RentBill.query.filter(
        RentBill.period_start >= month_start,
        RentBill.period_start <= today
    ).all()
    total_receivable = sum(b.total_amount for b in monthly_bills)
    
    total_paid = 0
    for b in monthly_bills:
        payments = PaymentRecord.query.filter_by(bill_id=b.id).all()
        total_paid += sum(p.amount for p in payments)
    
    content = f"""# 📚 房屋管理知识库

> 最后更新：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 📊 概览

| 指标 | 数值 |
|------|------|
| 总房间 | {len(rooms)} 间 |
| 已出租 | {len(active_tenancies)} 间 |
| 空置 | {len(rooms) - len(active_tenancies)} 间 |
| 本月应收 | ¥{total_receivable} |
| 本月实收 | ¥{total_paid} |

## 🏠 房间列表

| 房间 | 楼层 | 类型 | 状态 | 租客 |
|------|------|------|------|------|
"""
    
    for room in rooms:
        tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
        tenant_name = tenancy.tenant_name if tenancy else '空置'
        status = '已出租' if tenancy else '空置'
        content += f"| [[房间-{room.name}]] | {room.floor}层 | {room.room_type} | {status} | {tenant_name} |\n"
    
    content += f"""
## 📋 活跃租约

| 房间 | 租客 | 月租金 | 开始日期 | 到期 |
|------|------|--------|----------|------|
"""
    for t in active_tenancies:
        room = t.room
        end = t.end_date or '进行中'
        content += f"| [[房间-{room.name}]] | {t.tenant_name} | ¥{t.monthly_rent} | {t.start_date} | {end} |\n"
    
    content += """
---
*知识库由系统自动维护，点击页面标题可查看详情*
"""
    
    write_wiki_page('index.md', content)
    return 'index.md'


# ============================================================
# 统一同步接口
# ============================================================
def sync_all():
    """同步所有知识库页面"""
    ensure_wiki_dir()
    
    # 同步首页
    sync_index_page()
    
    # 同步所有房间
    rooms = Room.query.all()
    for room in rooms:
        sync_room_page(room.id)
    
    # 同步所有活跃租约
    tenancies = TenancyRecord.query.filter_by(status='active').all()
    for t in tenancies:
        sync_tenancy_page(t.id)
    
    # 同步最近账单（近3个月）
    three_months_ago = datetime.now().date() - timedelta(days=90)
    bills = RentBill.query.filter(
        RentBill.period_start >= three_months_ago
    ).all()
    for b in bills:
        sync_bill_page(b.id)
    
    return {
        'rooms': len(rooms),
        'tenancies': len(tenancies),
        'bills': len(bills)
    }