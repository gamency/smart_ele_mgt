# migrate_add_smart_fields.py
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

        # 检查 meter_readings 表是否存在
        if 'meter_readings' not in inspector.get_table_names():
            print("❌ meter_readings 表不存在，请先创建")
            return

        # 获取现有列
        existing_columns = [col['name'] for col in inspector.get_columns('meter_readings')]
        alter_statements = []

        if 'source' not in existing_columns:
            alter_statements.append("ALTER TABLE meter_readings ADD COLUMN source TEXT DEFAULT 'manual'")
        if 'photo_path' not in existing_columns:
            alter_statements.append("ALTER TABLE meter_readings ADD COLUMN photo_path TEXT")
        if 'confidence' not in existing_columns:
            alter_statements.append("ALTER TABLE meter_readings ADD COLUMN confidence REAL")
        if 'batch_id' not in existing_columns:
            alter_statements.append("ALTER TABLE meter_readings ADD COLUMN batch_id TEXT")
        if 'time_label' not in existing_columns:
            alter_statements.append("ALTER TABLE meter_readings ADD COLUMN time_label TEXT")

        if not alter_statements:
            print("✅ 所有字段已存在，无需迁移")
            return

        for sql in alter_statements:
            print(f"执行: {sql}")
            conn.execute(text(sql))
        
        conn.commit()
        conn.close()
        print("✅ 数据库迁移完成！")

if __name__ == '__main__':
    print("⚠️ 请确保已备份数据库（electric_meter.db）再继续！")
    confirm = input("确认执行迁移？(y/n): ")
    if confirm.lower() == 'y':
        run_migration()
    else:
        print("已取消")