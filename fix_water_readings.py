#!/usr/bin/env python3
# fix_water_readings.py
"""
修正 206 房间在 2026-09-01 被误标为 electric 的水表读数
"""

import sys
import os
sys.path.insert(0, '/mnt/ai-storage/eletric_statistics')

from app import create_app
from models import db, MeterReading
from datetime import date

app = create_app()
app.app_context().push()

room_id = 10
target_date = date(2026, 9, 1)

# 查找所有在 2026-09-01 的 reading_value=93.0 且 resource_type='electric' 的记录
records = MeterReading.query.filter(
    MeterReading.room_id == room_id,
    MeterReading.reading_date == target_date,
    MeterReading.reading_value == 93.0,
    MeterReading.resource_type == 'electric'
).all()

if not records:
    print("✅ 没有找到被误标为 electric 的水表读数")
else:
    print(f"🔍 找到 {len(records)} 条记录，将改为 cold_water：")
    for r in records:
        print(f"   ID={r.id}, point={r.point_id}, value={r.reading_value}")
        r.resource_type = 'cold_water'
    db.session.commit()
    print("✅ 已修正")

# 同时检查是否有 51.0 的类似问题
records51 = MeterReading.query.filter(
    MeterReading.room_id == room_id,
    MeterReading.reading_date == target_date,
    MeterReading.reading_value == 51.0,
    MeterReading.resource_type == 'electric'
).all()
if records51:
    print(f"🔍 找到 {len(records51)} 条 51.0 的记录，也改为 cold_water：")
    for r in records51:
        print(f"   ID={r.id}, point={r.point_id}, value={r.reading_value}")
        r.resource_type = 'cold_water'
    db.session.commit()
    print("✅ 已修正")
