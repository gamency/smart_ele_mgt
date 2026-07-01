#!/usr/bin/env python3
"""
数据库迁移脚本：保留所有数据，只新增表和修复字段
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'electric_meter.db')

def migrate():
    print(f"数据库路径: {DB_PATH}")

    if not os.path.exists(DB_PATH):
        print("数据库不存在，无需迁移")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # ========== 1. 检查并创建 power_company_daily 表 ==========
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='power_company_daily';")
    if cursor.fetchone():
        print("✓ power_company_daily 表已存在，跳过")
    else:
        cursor.execute("""
            CREATE TABLE power_company_daily (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_date DATE NOT NULL UNIQUE,
                total_kwh FLOAT NOT NULL,
                input_source VARCHAR(20) DEFAULT 'manual',
                note VARCHAR(200),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        print("✓ 创建 power_company_daily 表")

    # ========== 2. 检查 daily_stats 表是否有 exact_kwh 字段 ==========
    cursor.execute("PRAGMA table_info(daily_stats);")
    columns = {col[1]: col for col in cursor.fetchall()}

    if 'exact_kwh' not in columns:
        print("⚠ daily_stats 表缺少 exact_kwh 字段，需要添加...")
        # SQLite 不支持直接添加列带默认值，需要重建表
        print("  需要重建 daily_stats 表...")

        # 获取现有数据
        cursor.execute("SELECT * FROM daily_stats LIMIT 1;")
        existing_cols = [d[0] for d in cursor.description]
        print(f"  现有字段: {existing_cols}")

        # 备份数据
        cursor.execute("SELECT * FROM daily_stats;")
        all_data = cursor.fetchall()
        print(f"  备份 {len(all_data)} 条数据")

        # 删除旧表，创建新表
        cursor.execute("DROP TABLE daily_stats;")
        cursor.execute("""
            CREATE TABLE daily_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                stat_date DATE NOT NULL,
                exact_kwh FLOAT DEFAULT 0,
                estimated_kwh FLOAT DEFAULT 0,
                total_kwh FLOAT DEFAULT 0,
                total_cost FLOAT DEFAULT 0,
                cumulative_kwh FLOAT DEFAULT 0,
                status VARCHAR(20) DEFAULT 'missing',
                estimation_note VARCHAR(200) DEFAULT '',
                UNIQUE (room_id, stat_date)
            );
        """)

        # 恢复数据（映射旧字段到新字段）
        # 旧字段: id, room_id, stat_date, exact_kwh, estimated_kwh, total_kwh, total_cost, cumulative_kwh, status, estimation_note
        # 如果旧表已有这些字段，直接插入
        if len(existing_cols) >= 10:
            placeholders = ','.join(['?' for _ in existing_cols])
            cursor.executemany(f"INSERT INTO daily_stats ({','.join(existing_cols)}) VALUES ({placeholders})", all_data)
        else:
            # 旧表缺少字段，需要适配
            print(f"  旧表字段数: {len(existing_cols)}，需要适配插入")
            # 简单处理：只插入存在的字段
            for row in all_data:
                # 构造插入语句，缺失字段用默认值
                cursor.execute("""
                    INSERT INTO daily_stats (id, room_id, stat_date, exact_kwh, estimated_kwh, total_kwh, total_cost, cumulative_kwh, status, estimation_note)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, row + (0, '') if len(row) < 10 else row)

        print(f"  ✓ 恢复 {len(all_data)} 条数据")
    else:
        print("✓ daily_stats 表已有 exact_kwh 字段")

    conn.commit()
    conn.close()
    print("\n✅ 数据库迁移完成！")

if __name__ == '__main__':
    migrate()
