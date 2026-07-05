#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用电管理系统 - 数据诊断修复脚本
运行方式: python fix_data.py
"""

import sqlite3
import os
from datetime import datetime, timedelta

DB_PATH = 'electric_meter.db'

def diagnose():
    """诊断07-01数据问题"""
    if not os.path.exists(DB_PATH):
        print(f"❌ 数据库文件不存在: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    print("=" * 70)
    print("🔍 数据诊断报告")
    print("=" * 70)

    # 1. 查看07-01的MeterReading
    print("\n📊 07-01 MeterReading（原始读数）:")
    cursor.execute("""
        SELECT r.name, r.floor, mr.point_id, mp.point_name, mr.reading_value
        FROM meter_readings mr
        JOIN rooms r ON mr.room_id = r.id
        JOIN meter_points mp ON mr.point_id = mp.id
        WHERE mr.reading_date = '2026-07-01'
        ORDER BY r.floor, r.name, mr.point_id
    """)
    rows = cursor.fetchall()
    if not rows:
        print("  ⚠️ 07-01 没有任何读数记录！")
    else:
        for row in rows:
            print(f"  {row['name']}({row['floor']}层) - {row['point_name']}: {row['reading_value']}")

    # 2. 查看07-01各房间读数点数
    print("\n📊 07-01 各房间读数点数:")
    cursor.execute("""
        SELECT r.name, COUNT(mr.point_id) as point_count,
               GROUP_CONCAT(mr.point_id) as points
        FROM meter_readings mr
        JOIN rooms r ON mr.room_id = r.id
        WHERE mr.reading_date = '2026-07-01'
        GROUP BY r.name
        ORDER BY r.floor, r.name
    """)
    for row in cursor.fetchall():
        status = "✅" if row['point_count'] >= 2 else "⚠️"
        print(f"  {status} {row['name']}: {row['point_count']}个点 ({row['points']})")

    # 3. 查看07-01的DailyStat
    print("\n📊 07-01 DailyStat（缓存数据）:")
    cursor.execute("""
        SELECT r.name, ds.total_kwh, ds.exact_kwh, ds.cumulative_kwh, ds.status
        FROM daily_stats ds
        JOIN rooms r ON ds.room_id = r.id
        WHERE ds.stat_date = '2026-07-01'
        ORDER BY r.floor, r.name
    """)
    rows = cursor.fetchall()
    if not rows:
        print("  ⚠️ 07-01 没有任何 DailyStat 记录！")
    else:
        for row in rows:
            print(f"  {row['name']}: total={row['total_kwh']}, exact={row['exact_kwh']}, "
                  f"cumulative={row['cumulative_kwh']}, status={row['status']}")

    # 4. 整栋合计
    print("\n📊 07-01 整栋合计:")
    cursor.execute("""
        SELECT SUM(total_kwh) as total_sum, SUM(exact_kwh) as exact_sum,
               SUM(cumulative_kwh) as cum_sum
        FROM daily_stats
        WHERE stat_date = '2026-07-01'
    """)
    row = cursor.fetchone()
    print(f"  total_kwh SUM = {row['total_sum'] or 0}")
    print(f"  exact_kwh SUM = {row['exact_sum'] or 0}")
    print(f"  cumulative_kwh SUM = {row['cum_sum'] or 0}")

    # 5. 检查06-30的数据（用于对比）
    print("\n📊 06-30 DailyStat（前一天，用于对比）:")
    cursor.execute("""
        SELECT r.name, ds.total_kwh, ds.exact_kwh, ds.cumulative_kwh
        FROM daily_stats ds
        JOIN rooms r ON ds.room_id = r.id
        WHERE ds.stat_date = '2026-06-30'
        ORDER BY r.floor, r.name
    """)
    for row in cursor.fetchall():
        print(f"  {row['name']}: total={row['total_kwh']}, exact={row['exact_kwh']}, "
              f"cumulative={row['cumulative_kwh']}")

    conn.close()
    print("\n" + "=" * 70)

if __name__ == '__main__':
    diagnose()
