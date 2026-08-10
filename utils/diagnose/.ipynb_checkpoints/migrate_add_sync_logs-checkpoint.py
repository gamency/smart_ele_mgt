#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库迁移：创建 smart_sync_logs 表（记录所有智能抄表同步记录，含成功/失败）
运行方式：python migrate_add_sync_logs.py
"""

import os
from sqlalchemy import text
from app import create_app
from models import db

def run_migration():
    app = create_app()
    with app.app_context():
        conn = db.engine.connect()
        inspector = db.inspect(db.engine)

        # 检查表是否已存在
        if 'smart_sync_logs' in inspector.get_table_names():
            print("⏭️  表 smart_sync_logs 已存在，跳过创建")
            conn.close()
            return

        # 创建表
        create_sql = """
        CREATE TABLE smart_sync_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            local_id TEXT NOT NULL,
            room_id INTEGER NOT NULL,
            read_date TEXT NOT NULL,
            point_id INTEGER,
            time_label TEXT,
            photo_path TEXT,
            source TEXT DEFAULT 'ai',
            status TEXT NOT NULL,
            reading_value REAL,
            error_msg TEXT,
            raw_text TEXT,
            confidence REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (room_id) REFERENCES rooms (id)
        )
        """
        
        print("📦 创建表: smart_sync_logs")
        conn.execute(text(create_sql))
        conn.commit()
        conn.close()
        
        print("✅ 表 smart_sync_logs 创建成功！")
        print("   字段说明：")
        print("   - batch_id: 同步批次号")
        print("   - local_id: 客户端生成的唯一ID")
        print("   - room_id: 房间ID")
        print("   - read_date: 抄表日期")
        print("   - point_id: 归属时间点 (0/10/12/15/18/21/24)")
        print("   - time_label: 时段标签")
        print("   - photo_path: 照片存储路径")
        print("   - source: 来源 (ai/manual)")
        print("   - status: 状态 (success/error/manual)")
        print("   - reading_value: 识别/输入的读数")
        print("   - error_msg: 错误信息")
        print("   - raw_text: OCR原始识别文本")
        print("   - confidence: 置信度")
        print("   - created_at: 创建时间")

if __name__ == '__main__':
    print("⚠️  请确保已备份数据库（electric_meter.db）再继续！")
    confirm = input("确认执行迁移？(y/n): ")
    if confirm.lower() == 'y':
        run_migration()
    else:
        print("已取消")