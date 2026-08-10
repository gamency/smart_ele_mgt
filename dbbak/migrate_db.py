# migrate_db.py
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

        # 1.1 检查并添加 rooms 表的新字段
        rooms_columns = [col['name'] for col in inspector.get_columns('rooms')]
        alter_statements = []

        if 'meter_type' not in rooms_columns:
            alter_statements.append("ALTER TABLE rooms ADD COLUMN meter_type TEXT DEFAULT 'mechanical'")
        if 'last_reading' not in rooms_columns:
            alter_statements.append("ALTER TABLE rooms ADD COLUMN last_reading REAL")
        if 'last_reading_date' not in rooms_columns:
            alter_statements.append("ALTER TABLE rooms ADD COLUMN last_reading_date TEXT")

        for sql in alter_statements:
            print(f"执行: {sql}")
            conn.execute(text(sql))

        # 1.2 创建 smart_readings 表（如果不存在）
        if 'smart_readings' not in inspector.get_table_names():
            create_sql = """
            CREATE TABLE smart_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                reading REAL NOT NULL,
                read_date TEXT NOT NULL,
                read_time TEXT,
                time_label TEXT,
                source TEXT NOT NULL DEFAULT 'ai',
                photo_path TEXT,
                confidence REAL,
                batch_id TEXT,
                confirmed BOOLEAN DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (room_id) REFERENCES rooms (id)
            )
            """
            print("创建表: smart_readings")
            conn.execute(text(create_sql))
        else:
            print("表 smart_readings 已存在，跳过创建")

        conn.commit()
        conn.close()
        print("数据库迁移完成！")

if __name__ == '__main__':
    print("⚠️ 请确保已备份数据库（electric_meter.db）再继续！")
    confirm = input("确认执行迁移？(y/n): ")
    if confirm.lower() == 'y':
        run_migration()
    else:
        print("已取消")