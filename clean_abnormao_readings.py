#!/usr/bin/env python3
# clean_abnormal_readings.py
"""
清理 206 房间的异常读数（93.0 和 51.0）
运行前请确保已备份数据库！
"""

import sys
import os
sys.path.insert(0, '/mnt/ai-storage/eletric_statistics')

from app import create_app
from models import db, MeterReading
from utils.calc import recalculate_from_date
from datetime import date

app = create_app()
app.app_context().push()

room_id = 10
target_date = date(2026, 9, 1)
abnormal_values = [93.0, 51.0]

print("="*70)
print(f"🧹 清理 206 房间 (ID={room_id}) 的异常读数")
print(f"   日期: {target_date}")
print(f"   异常值: {abnormal_values}")
print("="*70)

# 1. 查找所有异常记录
abnormal_records = MeterReading.query.filter(
    MeterReading.room_id == room_id,
    MeterReading.reading_date == target_date,
    MeterReading.reading_value.in_(abnormal_values),
    MeterReading.resource_type == 'electric'
).all()

if not abnormal_records:
    print("✅ 未找到异常读数，无需清理。")
    sys.exit(0)

print(f"\n🔍 找到 {len(abnormal_records)} 条异常记录：")
for r in abnormal_records:
    print(f"   ID={r.id}, point={r.point_id}, value={r.reading_value}, source={r.source}")

# 2. 确认删除
confirm = input("\n⚠️ 确认删除这些记录？(y/N): ")
if confirm.lower() != 'y':
    print("❌ 已取消")
    sys.exit(0)

# 3. 删除
for r in abnormal_records:
    db.session.delete(r)
db.session.commit()
print(f"✅ 已删除 {len(abnormal_records)} 条异常记录")

# 4. 重新计算从 2026-09-01 开始的统计数据
print("\n🔄 重新计算日统计数据...")
recalculate_from_date(room_id, target_date)
print("✅ 重新计算完成")

# 5. 验证修正后的数据
print("\n📋 验证修正后的 MeterReading 记录：")
remaining = MeterReading.query.filter(
    MeterReading.room_id == room_id,
    MeterReading.reading_date == target_date,
    MeterReading.resource_type == 'electric'
).order_by(MeterReading.point_id).all()
if remaining:
    for r in remaining:
        print(f"   point={r.point_id}, value={r.reading_value}")
else:
    print("   (无记录)")

print("\n✅ 清理完成！请刷新页面查看效果。")
