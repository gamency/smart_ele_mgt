#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库迁移：为 meter_readings 表添加智能抄表相关字段
运行方式：python migrate_add_smart_fields.py
"""

import os
import sqlite3
from sqlalchemy import text
from app import create_app
from models import db

def run_migration():
    app = create_app()
    with app.app_context():
        conn = db.engine.connect()
        inspector = db.inspect(db.engine)

        # 检查表是否存在
        if 'meter_readings' not in inspector.get_table_names():
            print("❌ 表 meter_readings 不存在，请先创建基础表结构")
            return

        # 获取现有列名
        existing_columns = [col['name'] for col in inspector.get_columns('meter_readings')]
        alter_statements = []

        # 定义要添加的字段 (字段名, SQL类型, 默认值, 是否可为空)
        fields_to_add = [
            ('source', "TEXT", "'manual'", True),
            ('photo_path', "TEXT", None, True),
            ('confidence', "REAL", None, True),
            ('batch_id', "TEXT", None, True),
            ('time_label', "TEXT", None, True),
        ]

        for field_name, sql_type, default, nullable in fields_to_add:
            if field_name not in existing_columns:
                default_clause = f"DEFAULT {default}" if default is not None else ""
                null_clause = "" if nullable else "NOT NULL"
                sql = f"ALTER TABLE meter_readings ADD COLUMN {field_name} {sql_type} {null_clause} {default_clause}".strip()
                alter_statements.append(sql)
            else:
                print(f"⏭️  字段 '{field_name}' 已存在，跳过")

        if not alter_statements:
            print("✅ 所有字段已存在，无需迁移")
            return

        # 执行所有 ALTER 语句
        for sql in alter_statements:
            print(f"执行: {sql}")
            conn.execute(text(sql))

        conn.commit()
        conn.close()
        print("✅ 数据库迁移完成！")

if __name__ == '__main__':
    print("⚠️  请确保已备份数据库（electric_meter.db）再继续！")
    confirm = input("确认执行迁移？(y/n): ")
    if confirm.lower() == 'y':
        run_migration()
    else:
        print("已取消")