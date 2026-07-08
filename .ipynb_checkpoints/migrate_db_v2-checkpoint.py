import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'electric_meter.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(power_company_bills)")
    columns = [row[1] for row in cursor.fetchall()]

    if 'updated_by' not in columns:
        cursor.execute("ALTER TABLE power_company_bills ADD COLUMN updated_by VARCHAR(50) DEFAULT 'system'")
        print("✅ added updated_by")

    if 'edit_count' not in columns:
        cursor.execute("ALTER TABLE power_company_bills ADD COLUMN edit_count INTEGER DEFAULT 0")
        print("✅ added edit_count")

    if 'updated_at' not in columns:
        cursor.execute("ALTER TABLE power_company_bills ADD COLUMN updated_at DATETIME")
        cursor.execute("UPDATE power_company_bills SET updated_at = input_date WHERE updated_at IS NULL")
        print("✅ added updated_at")

    conn.commit()
    conn.close()
    print("🎉 数据库迁移完成！")

if __name__ == '__main__':
    migrate()
