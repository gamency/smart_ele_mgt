#!/usr/bin/env python3
"""
修复脚本：从数据库中最早的 stat_date 开始重新计算所有房间的 DailyStat
解决 initial_date 晚于部分数据日期导致的数据未更新问题
"""

from app import app
from models import db, Room, DailyStat
from utils.calc import recalculate_from_date

with app.app_context():
    # 找到最早的 stat_date
    earliest_stat = db.session.query(db.func.min(DailyStat.stat_date)).scalar()

    if earliest_stat is None:
        print("数据库中没有 DailyStat 数据")
        exit(0)

    print(f"数据库中最早的 stat_date: {earliest_stat}")
    print(f"开始从 {earliest_stat} 重新计算所有房间...")

    rooms = Room.query.filter_by(status='active').order_by(Room.id).all()

    for room in rooms:
        print(f"  Room {room.id}: {room.name} 从 {earliest_stat} 开始重新计算...", end=" ")
        recalculate_from_date(room.id, earliest_stat)
        print("完成")

    print("✅ 全部完成！所有历史数据已重新计算。")
    print("请刷新对账中心页面查看效果。")
