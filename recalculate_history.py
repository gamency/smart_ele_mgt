#!/usr/bin/env python3
"""
重新计算所有历史 DailyStat 数据
修复 exact_kwh 统计口径
"""

from app import app
from models import db, Room
from utils.calc import recalculate_from_date

with app.app_context():
    rooms = Room.query.filter_by(status='active').all()
    print(f"开始重新计算 {len(rooms)} 个房间的历史数据...")

    for room in rooms:
        print(f"  处理房间: {room.name} (ID={room.id})...")
        recalculate_from_date(room.id, room.initial_date)
        print(f"    完成")

    print("\n全部完成！请刷新对账中心页面查看效果。")
