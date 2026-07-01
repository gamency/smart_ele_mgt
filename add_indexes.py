"""
数据库索引优化脚本
运行方式: python add_indexes.py
"""
from app import app
from models import db
from sqlalchemy import text

with app.app_context():
    # 检查索引是否已存在
    def index_exists(table, name):
        result = db.session.execute(text(f"SELECT name FROM sqlite_master WHERE type='index' AND name='{name}'"))
        return result.fetchone() is not None

    indexes = [
        # DailyStat 索引
        ("daily_stats", "ix_daily_stat_date", "CREATE INDEX ix_daily_stat_date ON daily_stats(stat_date)"),
        ("daily_stats", "ix_daily_stat_room_date", "CREATE INDEX ix_daily_stat_room_date ON daily_stats(room_id, stat_date)"),
        ("daily_stats", "ix_daily_stat_room_date_status", "CREATE INDEX ix_daily_stat_room_date_status ON daily_stats(room_id, stat_date, status)"),

        # MeterReading 索引
        ("meter_readings", "ix_reading_room_date", "CREATE INDEX ix_reading_room_date ON meter_readings(room_id, reading_date)"),
        ("meter_readings", "ix_reading_date_point", "CREATE INDEX ix_reading_date_point ON meter_readings(reading_date, point_id)"),

        # PowerCompanyDaily 索引
        ("power_company_daily", "ix_pc_daily_date", "CREATE INDEX ix_pc_daily_date ON power_company_daily(record_date)"),
    ]

    for table, name, sql in indexes:
        if not index_exists(table, name):
            print(f"创建索引: {name}")
            db.session.execute(text(sql))
        else:
            print(f"索引已存在: {name}")

    db.session.commit()
    print("\n索引优化完成！")
