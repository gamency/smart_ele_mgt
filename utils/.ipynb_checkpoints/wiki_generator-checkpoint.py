# utils/wiki_generator.py
"""
LLM Wiki 生成器
使用 LLM 生成结构化的知识页面
"""

from models import db, Room, TenancyRecord, RentBill, PaymentRecord, MeterReading
from utils.llm_client import call_llm
from utils.wiki_sync import write_wiki_page
from datetime import datetime
import json


def generate_room_page(room_id):
    """使用 LLM 生成房间知识页面"""
    room = Room.query.get(room_id)
    if not room:
        return None
    
    # 收集数据
    tenancy = TenancyRecord.query.filter_by(room_id=room_id, status='active').first()
    bills = RentBill.query.filter_by(room_id=room_id).order_by(
        RentBill.period_start.desc()
    ).limit(6).all()
    
    # 最近抄表
    electric_readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.resource_type == 'electric'
    ).order_by(MeterReading.reading_date.desc()).limit(2).all()
    
    data = {
        "room": {
            "name": room.name,
            "floor": room.floor,
            "type": room.room_type,
            "status": room.status,
            "price_per_kwh": room.price_per_kwh,
        },
        "tenancy": {
            "has_tenancy": tenancy is not None,
            "tenant_name": tenancy.tenant_name if tenancy else None,
            "start_date": tenancy.start_date.strftime('%Y-%m-%d') if tenancy else None,
            "end_date": tenancy.end_date.strftime('%Y-%m-%d') if tenancy and tenancy.end_date else None,
            "monthly_rent": tenancy.monthly_rent if tenancy else None,
            "deposit": tenancy.deposit if tenancy else None,
        },
        "bills": [
            {
                "period": f"{b.period_start}~{b.period_end}",
                "total": b.total_amount,
                "status": b.status,
            }
            for b in bills
        ],
        "electric": {
            "latest": electric_readings[0].reading_value if electric_readings else None,
            "previous": electric_readings[1].reading_value if len(electric_readings) >= 2 else None,
        }
    }
    
    # 构建 Prompt
    system_prompt = """
你是一个专业的房屋管理知识库编辑助手。

任务：根据房东提供的房屋数据，生成一个清晰、易读的知识页面。

风格要求：
1. 使用中文，房东视角，专业但友好
2. 用 Markdown 格式，结构清晰
3. 重点突出租客信息和租约状态
4. 如果房间已出租，说明租客、月租金、租期
5. 如果房间空置，明确标注
6. 包含最近的账单摘要
7. 用 emoji 增加可读性（🏠 👤 💰 📋 等）

不要编造数据，只使用提供的数据。
"""
    
    user_prompt = f"""
请根据以下数据生成房间「{room.name}」的知识页面：

## 房间信息
- 名称：{data['room']['name']}
- 楼层：{data['room']['floor']}层
- 类型：{data['room']['type']}
- 电价：¥{data['room']['price_per_kwh']}/度

## 租约状态
- 是否已出租：{'是' if data['tenancy']['has_tenancy'] else '否'}
{f"- 租客：{data['tenancy']['tenant_name']}" if data['tenancy']['tenant_name'] else ''}
{f"- 月租金：¥{data['tenancy']['monthly_rent']}" if data['tenancy']['monthly_rent'] else ''}
{f"- 起租日期：{data['tenancy']['start_date']}" if data['tenancy']['start_date'] else ''}
{f"- 押金：¥{data['tenancy']['deposit']}" if data['tenancy']['deposit'] else ''}

## 最近账单
{json.dumps(data['bills'], ensure_ascii=False, indent=2) if data['bills'] else '暂无账单'}

## 最近用电
- 最新读数：{data['electric']['latest']} 度
- 上次读数：{data['electric']['previous']} 度
{f"- 最近用量：{data['electric']['latest'] - data['electric']['previous']} 度" if data['electric']['latest'] and data['electric']['previous'] else ''}

请生成一个完整的 Markdown 页面。
"""
    
    # 调用 LLM
    content = call_llm([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ])
    
    # 写入文件
    path = f"房屋结构/房间-{room.name}.md"
    write_wiki_page(path, content)
    return path


def generate_tenancy_page(tenancy_id):
    """使用 LLM 生成租约知识页面"""
    tenancy = TenancyRecord.query.get(tenancy_id)
    if not tenancy:
        return None
    
    room = tenancy.room
    bills = RentBill.query.filter_by(tenancy_id=tenancy_id).order_by(
        RentBill.period_start.desc()
    ).all()
    
    data = {
        "room": room.name,
        "tenant": tenancy.tenant_name,
        "start_date": tenancy.start_date.strftime('%Y-%m-%d'),
        "end_date": tenancy.end_date.strftime('%Y-%m-%d') if tenancy.end_date else "进行中",
        "monthly_rent": tenancy.monthly_rent,
        "deposit": tenancy.deposit or 0,
        "billing_mode": "按租期" if tenancy.billing_mode == 'term' else "自然月",
        "bill_count": len(bills),
        "total_amount": sum(b.total_amount for b in bills),
    }
    
    system_prompt = """
你是一个专业的房屋管理知识库编辑助手。

任务：生成租约知识页面。

风格要求：
1. 中文，房东视角，专业友好
2. 用 Markdown 格式
3. 突出租客信息、租期、租金
4. 包含押金和账单概况
5. 用 emoji 增加可读性
"""
    
    user_prompt = f"""
请根据以下数据生成租约知识页面：

- 房间：{data['room']}
- 租客：{data['tenant']}
- 租期：{data['start_date']} ~ {data['end_date']}
- 月租金：¥{data['monthly_rent']}
- 押金：¥{data['deposit']}
- 出账模式：{data['billing_mode']}
- 账单数量：{data['bill_count']} 笔
- 累计应收：¥{data['total_amount']}

请生成完整的 Markdown 页面。
"""
    
    content = call_llm([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ])
    
    path = f"租约/租约-{room.name}-{tenancy.tenant_name}.md"
    write_wiki_page(path, content)
    return path