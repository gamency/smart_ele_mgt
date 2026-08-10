#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🏠 自建房分户用电管理系统 - 诊断脚本
用法: python diagnose.py [--date YYYY-MM-DD] [--start YYYY-MM-DD] [--end YYYY-MM-DD]
"""

import sys
import os
import argparse
from datetime import datetime, timedelta

# 确保能找到项目模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from models import db, Room, MeterPoint, MeterReading, DailyStat, PowerCompanyBill, PowerCompanyDaily, MeterChange
from utils.calc import get_homepage_reconciliation, get_building_stats, get_period_stats
from sqlalchemy import func

app = create_app()

def print_section(title):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)

def print_sub(title):
    print(f"\n  ▸ {title}")
    print("  " + "-" * 60)

def check_database_tables():
    """1. 检查数据库表是否存在及记录数"""
    print_section("1. 数据库表状态检查")

    tables = [
        ('rooms', Room),
        ('meter_points', MeterPoint),
        ('meter_readings', MeterReading),
        ('daily_stats', DailyStat),
        ('power_company_bills', PowerCompanyBill),
        ('power_company_daily', PowerCompanyDaily),
        ('meter_changes', MeterChange),
    ]

    for name, model in tables:
        count = model.query.count()
        status = "✅" if count > 0 else "⚠️"
        print(f"  {status} {name:25s} 记录数: {count}")

def check_rooms():
    """2. 检查房间配置"""
    print_section("2. 房间配置检查")

    rooms = Room.query.order_by(Room.floor, Room.sort_order).all()
    print(f"  总房间数: {len(rooms)}")
    print()

    for r in rooms:
        status = "🟢" if r.status == 'active' else "🔴"
        print(f"  {status} ID={r.id:2d} | 楼层={r.floor} | {r.name:12s} | 类型={r.room_type:8s} | "
              f"电价=¥{r.price_per_kwh} | 初始读数={r.initial_reading} | 状态={r.status}")

def check_meter_points():
    """3. 检查抄表点位"""
    print_section("3. 抄表点位检查")

    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()
    print(f"  总点位数: {len(points)}")
    for p in points:
        print(f"  ✅ ID={p.id} | {p.point_name} | 排序={p.sort_order}")

def check_meter_readings(start_date, end_date):
    """4. 检查电表读数数据"""
    print_section(f"4. 电表读数检查 ({start_date} ~ {end_date})")

    total_days = (end_date - start_date).days + 1
    print(f"  查询区间: {total_days} 天")
    print()

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    for r in rooms:
        print_sub(f"房间: {r.name} (ID={r.id}, {r.floor}层)")

        current = start_date
        while current <= end_date:
            readings = MeterReading.query.filter_by(
                room_id=r.id, 
                reading_date=current
            ).all()

            if readings:
                reading_map = {rd.point_id: rd.reading_value for rd in readings}
                point_strs = []
                for p in points:
                    if p.id in reading_map:
                        point_strs.append(f"{p.point_name}={reading_map[p.id]}")
                    else:
                        point_strs.append(f"{p.point_name}=❌")

                completeness = len(readings) / len(points) * 100
                icon = "✅" if completeness == 100 else "🟡" if completeness >= 50 else "🔴"
                print(f"    {icon} {current}: {len(readings)}/{len(points)}个点 | " + " | ".join(point_strs))
            else:
                print(f"    🔴 {current}: 无数据")

            current += timedelta(days=1)

def check_daily_stats(start_date, end_date):
    """5. 检查每日统计"""
    print_section(f"5. 每日统计检查 ({start_date} ~ {end_date})")

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    for r in rooms:
        print_sub(f"房间: {r.name} (ID={r.id})")

        stats = DailyStat.query.filter(
            DailyStat.room_id == r.id,
            DailyStat.stat_date >= start_date,
            DailyStat.stat_date <= end_date
        ).order_by(DailyStat.stat_date).all()

        if not stats:
            print(f"    ⚠️ 该区间无DailyStat记录！需要重新计算！")
            continue

        for s in stats:
            icon = "✅" if s.status == 'complete' else "🟡" if s.status == 'partial' else "🔴"
            print(f"    {icon} {s.stat_date}: 总={s.total_kwh:7.2f} | "
                  f"精确={s.exact_kwh:7.2f} | 估算={s.estimated_kwh:7.2f} | "
                  f"累计={s.cumulative_kwh:10.2f} | 状态={s.status:8s} | "
                  f"费用=¥{s.total_cost:.2f}")

def check_power_company_data(start_date, end_date):
    """6. 检查供电局数据"""
    print_section(f"6. 供电局数据检查 ({start_date} ~ {end_date})")

    # 区间账单
    bills = PowerCompanyBill.query.all()
    print_sub("区间账单 (power_company_bills)")
    if bills:
        for b in bills:
            print(f"  ✅ ID={b.id} | {b.period_start} ~ {b.period_end} | "
                  f"总度数={b.total_kwh} | 录入日期={b.input_date}")
    else:
        print("  ⚠️ 无区间账单记录")

    # 逐日数据
    print_sub("逐日数据 (power_company_daily)")
    daily_records = PowerCompanyDaily.query.filter(
        PowerCompanyDaily.record_date >= start_date,
        PowerCompanyDaily.record_date <= end_date
    ).order_by(PowerCompanyDaily.record_date).all()

    if daily_records:
        total = sum(d.total_kwh for d in daily_records)
        print(f"  ✅ 共 {len(daily_records)} 条记录，合计 {total:.2f} 度")
        for d in daily_records:
            print(f"     {d.record_date}: {d.total_kwh} 度")
    else:
        print("  ⚠️ 该区间无逐日数据")

def check_reconciliation_logic(start_date, end_date):
    """7. 检查对账逻辑 - 这是核心诊断"""
    print_section(f"7. 对账逻辑诊断 ({start_date} ~ {end_date})")

    with app.app_context():
        recon = get_homepage_reconciliation(start_date, end_date)

        print_sub("get_homepage_reconciliation 返回值")
        for key, value in recon.items():
            if key == 'daily_map':
                print(f"  {key}: {{...}} (共 {len(value)} 条)")
                for d, v in sorted(value.items()):
                    print(f"      {d}: {v} 度")
            elif key == 'daily_missing_days':
                print(f"  {key}: {len(value)} 天缺失")
                if value:
                    print(f"      缺失日期: {', '.join(str(d) for d in value[:10])}")
            elif key == 'bill':
                if value:
                    print(f"  {key}: ID={value.id} | {value.period_start}~{value.period_end} | {value.total_kwh}度")
                else:
                    print(f"  {key}: None")
            else:
                print(f"  {key}: {value}")

        # 手动验证daily求和
        print_sub("手动验证逐日求和")
        daily_sum = sum(recon['daily_map'].values())
        print(f"  daily_map 求和: {daily_sum:.2f} 度")
        print(f"  recon.power_kwh: {recon['power_kwh']}")
        print(f"  recon.source: {recon['source']}")
        print(f"  recon.status: {recon['status']}")

        if recon['source'] == 'bill':
            print(f"\n  ⚠️ 注意: 使用了bill数据({recon['power_kwh']})，而非daily求和({daily_sum:.2f})")
            if recon['bill']:
                bill = recon['bill']
                bill_days = (bill.period_end - bill.period_start).days + 1
                query_days = (end_date - start_date).days + 1
                print(f"  bill区间: {bill.period_start}~{bill.period_end} ({bill_days}天)")
                print(f"  查询区间: {start_date}~{end_date} ({query_days}天)")
                if bill_days != query_days:
                    print(f"  ❌ 区间不匹配！bill是{bill_days}天，查询是{query_days}天")
                    print(f"     这会导致: bill.total_kwh 是{bill_days}天的总和，")
                    print(f"     但系统对比的是查询区间({query_days}天)的跨期用电")
        elif recon['source'] == 'daily':
            print(f"\n  ✅ 使用了daily求和: {recon['power_kwh']:.2f} 度")
        else:
            print(f"\n  ⚠️ 无供电局数据")

def check_building_stats(start_date, end_date):
    """8. 检查整栋统计"""
    print_section(f"8. 整栋统计诊断 ({start_date} ~ {end_date})")

    with app.app_context():
        building = get_building_stats(start_date, end_date)

        print_sub("汇总数据")
        print(f"  total_system (日总累计): {building['total_system']:.2f} 度")
        print(f"  total_exact (精确合计):  {building['total_exact']:.2f} 度")
        print(f"  total_estimated (估算):  {building['total_estimated']:.2f} 度")
        print(f"  total_cross (跨期实际):  {building['total_cross']:.2f} 度")

        print_sub("各房间跨期用电")
        for item in building['room_cross_list']:
            r = item['room']
            print(f"  {r.name:12s} (ID={r.id:2d}): {item['cross_kwh']:8.2f} 度 | "
                  f"首读={item['first_info']['date'] if item['first_info'] else 'None'} | "
                  f"末读={item['last_info']['date'] if item['last_info'] else 'None'}")

def check_calculation_consistency(start_date, end_date):
    """9. 检查计算一致性 - 核心问题诊断"""
    print_section(f"9. 计算一致性诊断 ({start_date} ~ {end_date})")

    rooms = Room.query.filter_by(status='active').all()
    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    print_sub("逐日统计 vs 跨期用电 对比")

    for r in rooms:
        # 获取周期统计（日总累计）
        period = get_period_stats(r.id, start_date, end_date)

        # 获取跨期用电
        from utils.calc import get_cross_period_usage
        cross_kwh, first_info, last_info, days_span = get_cross_period_usage(r.id, start_date, end_date)

        diff = abs(period['total_kwh'] - cross_kwh)

        if diff > 0.1:
            icon = "⚠️"
            note = f"差异={diff:.2f}"
        else:
            icon = "✅"
            note = "一致"

        print(f"  {icon} {r.name:12s}: 日总累计={period['total_kwh']:8.2f} | "
              f"跨期用电={cross_kwh:8.2f} | {note}")

        if diff > 0.1:
            print(f"      日总: {period['valid_days']}/{period['all_days']}天有数据 | "
                  f"跨期: {days_span}天跨度")

def main():
    parser = argparse.ArgumentParser(description='用电管理系统诊断脚本')
    parser.add_argument('--date', type=str, help='指定日期 (YYYY-MM-DD)，默认今天')
    parser.add_argument('--start', type=str, help='查询开始日期 (YYYY-MM-DD)')
    parser.add_argument('--end', type=str, help='查询结束日期 (YYYY-MM-DD)')
    parser.add_argument('--all', action='store_true', help='运行所有检查')
    parser.add_argument('--table', type=int, help='只运行指定编号的检查 (1-9)')

    args = parser.parse_args()

    today = datetime.now().date()

    if args.date:
        check_date = datetime.strptime(args.date, '%Y-%m-%d').date()
    else:
        check_date = today

    if args.start and args.end:
        start_date = datetime.strptime(args.start, '%Y-%m-%d').date()
        end_date = datetime.strptime(args.end, '%Y-%m-%d').date()
    else:
        start_date = check_date.replace(day=1)
        end_date = check_date

    print("\n" + "🟢" * 35)
    print("  🏠 自建房分户用电管理系统 - 诊断报告")
    print(f"  诊断时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  查询区间: {start_date} ~ {end_date}")
    print("🟢" * 35)

    with app.app_context():
        checks = [
            ("数据库表状态", lambda: check_database_tables()),
            ("房间配置", lambda: check_rooms()),
            ("抄表点位", lambda: check_meter_points()),
            ("电表读数", lambda: check_meter_readings(start_date, end_date)),
            ("每日统计", lambda: check_daily_stats(start_date, end_date)),
            ("供电局数据", lambda: check_power_company_data(start_date, end_date)),
            ("对账逻辑", lambda: check_reconciliation_logic(start_date, end_date)),
            ("整栋统计", lambda: check_building_stats(start_date, end_date)),
            ("计算一致性", lambda: check_calculation_consistency(start_date, end_date)),
        ]

        if args.table:
            idx = args.table - 1
            if 0 <= idx < len(checks):
                print(f"\n  只运行检查 #{args.table}: {checks[idx][0]}")
                checks[idx][1]()
            else:
                print(f"错误: 检查编号 {args.table} 不存在 (1-{len(checks)})")
        elif args.all:
            for name, check_fn in checks:
                check_fn()
        else:
            # 默认运行关键检查
            check_database_tables()
            check_rooms()
            check_power_company_data(start_date, end_date)
            check_reconciliation_logic(start_date, end_date)
            check_building_stats(start_date, end_date)

    print("\n" + "=" * 70)
    print("  诊断完成")
    print("=" * 70 + "\n")

if __name__ == '__main__':
    main()
