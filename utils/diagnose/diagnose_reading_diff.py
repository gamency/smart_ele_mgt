#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
诊断跨期用电与系统精确合计差异
运行方式：python diagnose_reading_diff.py
支持交互式输入查询区间
"""

import os
import sys
from datetime import datetime, timedelta
from app import create_app
from models import db, Room, MeterReading, DailyStat
from sqlalchemy import func, and_

# ========== 工具函数 ==========

def parse_date_input(prompt, default=None):
    """交互式输入日期，支持默认值"""
    while True:
        user_input = input(prompt).strip()
        if not user_input and default:
            return default
        if not user_input:
            print("❌ 请输入有效日期")
            continue
        try:
            # 尝试解析 YYYY-MM-DD 格式
            return datetime.strptime(user_input, '%Y-%m-%d').date()
        except ValueError:
            print("❌ 日期格式错误，请使用 YYYY-MM-DD 格式，如 2026-07-01")
            continue

def get_cross_usage(room_id, start_date, end_date):
    """获取跨期用电（首尾差）"""
    first = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.asc(), MeterReading.point_id.asc()).first()
    
    last = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date,
        MeterReading.reading_value.isnot(None)
    ).order_by(MeterReading.reading_date.desc(), MeterReading.point_id.desc()).first()
    
    if first and last:
        cross = last.reading_value - first.reading_value
        return {
            'cross': round(cross, 2),
            'first_date': first.reading_date,
            'first_point': first.point_id,
            'first_value': first.reading_value,
            'last_date': last.reading_date,
            'last_point': last.point_id,
            'last_value': last.reading_value,
        }
    return None

def get_daily_exact_total(room_id, start_date, end_date):
    """获取系统精确合计（daily_stats.exact_kwh 累加）"""
    result = db.session.query(
        func.coalesce(func.sum(DailyStat.exact_kwh), 0)
    ).filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date,
        DailyStat.status.in_(['complete', 'partial'])
    ).scalar()
    return round(result or 0, 2)

def get_daily_status_counts(room_id, start_date, end_date):
    """统计区间内每天的状态"""
    stats = DailyStat.query.filter(
        DailyStat.room_id == room_id,
        DailyStat.stat_date >= start_date,
        DailyStat.stat_date <= end_date
    ).all()
    counts = {'complete': 0, 'partial': 0, 'missing': 0, 'incomplete': 0}
    for s in stats:
        status = s.status if s.status else 'missing'
        counts[status] = counts.get(status, 0) + 1
    total_days = (end_date - start_date).days + 1
    counts['total_days'] = total_days
    counts['recorded_days'] = len(stats)
    return counts

def print_room_detail(room_id, start_date, end_date):
    """打印单个房间的详细每日读数"""
    readings = MeterReading.query.filter(
        MeterReading.room_id == room_id,
        MeterReading.reading_date >= start_date,
        MeterReading.reading_date <= end_date
    ).order_by(MeterReading.reading_date, MeterReading.point_id).all()
    
    if not readings:
        print("   该区间无读数记录")
        return
    
    # 按日期分组
    days = {}
    point_names = {1:'00:00', 2:'10:00', 3:'12:00', 4:'15:00', 5:'18:00', 6:'21:00', 7:'24:00'}
    for r in readings:
        date_str = r.reading_date.strftime('%Y-%m-%d')
        if date_str not in days:
            days[date_str] = {}
        days[date_str][r.point_id] = r.reading_value
    
    # 打印表格
    print(f"\n   每日读数明细：")
    print(f"   {'日期':<12} {'00:00':>8} {'10:00':>8} {'12:00':>8} {'15:00':>8} {'18:00':>8} {'21:00':>8} {'24:00':>8}")
    print("   " + "-" * 80)
    for date_str in sorted(days.keys()):
        row = days[date_str]
        values = []
        for pt in [1,2,3,4,5,6,7]:
            val = row.get(pt, '')
            values.append(f"{val:>8}" if val else " " * 8)
        print(f"   {date_str:<12} {' '.join(values)}")

def main():
    app = create_app()
    with app.app_context():
        print("=" * 80)
        print("📊 跨期用电 vs 系统精确合计 差异诊断工具")
        print("=" * 80)
        print()
        
        # 获取当前月份的建议值
        today = datetime.now().date()
        default_start = today.replace(day=1)
        default_end = today
        
        # 交互式输入区间
        print("📅 请输入查询区间（支持 YYYY-MM-DD 格式）")
        print(f"   提示：直接回车使用默认区间 {default_start} 至 {default_end}")
        print()
        
        start_date = parse_date_input(f"起始日期（默认 {default_start}）：", default_start)
        end_date = parse_date_input(f"结束日期（默认 {default_end}）：", default_end)
        
        # 验证区间
        if start_date > end_date:
            print("❌ 起始日期不能晚于结束日期，请重新输入")
            return
        
        print()
        print(f"✅ 查询区间：{start_date} 至 {end_date}（共 {(end_date - start_date).days + 1} 天）")
        print()
        
        # 获取所有活跃房间
        rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
        
        if not rooms:
            print("❌ 没有活跃的房间")
            return
        
        print(f"🏠 共 {len(rooms)} 个房间")
        print("=" * 80)
        
        total_diff = 0
        room_results = []
        has_cross_data = False
        
        for room in rooms:
            cross_data = get_cross_usage(room.id, start_date, end_date)
            daily_exact = get_daily_exact_total(room.id, start_date, end_date)
            status_counts = get_daily_status_counts(room.id, start_date, end_date)
            
            if not cross_data:
                cross = None
                diff = None
                status = '❌ 无首尾读数'
            else:
                has_cross_data = True
                cross = cross_data['cross']
                diff = round(cross - daily_exact, 2)
                status = '✅' if abs(diff) < 0.1 else '⚠️ 差异'
            
            room_results.append({
                'room': room,
                'cross_data': cross_data,
                'daily_exact': daily_exact,
                'diff': diff,
                'status': status,
                'status_counts': status_counts,
                'cross': cross,
            })
            
            if diff is not None:
                total_diff += abs(diff)
        
        # 按差异绝对值排序
        room_results.sort(key=lambda x: abs(x['diff']) if x['diff'] is not None else 0, reverse=True)
        
        # ===== 打印报表 =====
        print("\n📋 逐房间对比明细：")
        print("-" * 90)
        print(f"{'房间':<12} {'跨期用电':>10} {'系统精确合计':>12} {'差异':>10} {'状态':<10} {'首尾日期':<20} {'天数状态':<12}")
        print("-" * 90)
        
        for item in room_results:
            room = item['room']
            cross = item['cross']
            daily = item['daily_exact']
            diff = item['diff']
            status = item['status']
            cross_data = item['cross_data']
            status_counts = item['status_counts']
            
            if cross_data:
                first_date = cross_data['first_date'].strftime('%m-%d')
                last_date = cross_data['last_date'].strftime('%m-%d')
                date_range = f"{first_date}→{last_date}"
            else:
                date_range = "无"
            
            day_status = f"{status_counts.get('complete',0)}/{status_counts.get('partial',0)}/{status_counts.get('missing',0)}"
            
            print(f"{room.name:<12} {cross if cross is not None else '--':>10} {daily:>12.2f} {diff if diff is not None else '--':>10} {status:<10} {date_range:<20} {day_status:<12}")
        
        # ===== 汇总统计 =====
        print("-" * 90)
        total_cross_sum = sum(item['cross'] for item in room_results if item['cross'] is not None)
        total_daily_sum = sum(item['daily_exact'] for item in room_results)
        total_diff_sum = total_cross_sum - total_daily_sum if total_cross_sum is not None else None
        
        print(f"\n📊 整栋汇总：")
        print(f"  跨期用电合计：{total_cross_sum if total_cross_sum is not None else '--':.2f} 度")
        print(f"  系统精确合计：{total_daily_sum:.2f} 度")
        if total_diff_sum is not None:
            print(f"  总差异：{total_diff_sum:.2f} 度")
            if total_diff_sum < 0:
                print(f"  ⚠️ 跨期用电比系统精确合计少 {abs(total_diff_sum):.2f} 度")
            elif total_diff_sum > 0:
                print(f"  ⚠️ 跨期用电比系统精确合计多 {abs(total_diff_sum):.2f} 度")
            else:
                print("  ✅ 两者完全一致")
        
        if not has_cross_data:
            print("\n⚠️ 该区间没有任何房间有首尾读数数据")
            return
        
        # ===== 找出差异最大的房间 =====
        max_diff_item = max(room_results, key=lambda x: abs(x['diff']) if x['diff'] is not None else 0)
        if max_diff_item['diff'] is not None and abs(max_diff_item['diff']) > 0.1:
            print(f"\n🔍 差异最大的房间：{max_diff_item['room'].name} (差异 {max_diff_item['diff']:.2f} 度)")
            print(f"   跨期用电：{max_diff_item['cross']:.2f} 度")
            print(f"   系统精确合计：{max_diff_item['daily_exact']:.2f} 度")
            if max_diff_item['cross_data']:
                cd = max_diff_item['cross_data']
                print(f"   首日：{cd['first_date']} 点{cd['first_point']} = {cd['first_value']}")
                print(f"   末日：{cd['last_date']} 点{cd['last_point']} = {cd['last_value']}")
            
            stats = max_diff_item['status_counts']
            print(f"\n   每日状态：总天数 {stats['total_days']}, 完整 {stats.get('complete',0)}, 部分 {stats.get('partial',0)}, 缺失 {stats.get('missing',0)}")
            
            # 诊断建议
            print(f"\n   💡 可能原因分析：")
            if stats.get('missing', 0) > 0:
                print(f"      - 有 {stats['missing']} 天完全缺失数据，导致日累计无法计算")
            if stats.get('partial', 0) > 0:
                print(f"      - 有 {stats['partial']} 天部分数据，日累计可能不完整")
            if max_diff_item['cross'] < max_diff_item['daily_exact']:
                print(f"      - 跨期用电 < 日累计：首尾读数覆盖天数少于区间总天数")
                print(f"      - 或每日累计包含了估算值（estimated_kwh）")
            elif max_diff_item['cross'] > max_diff_item['daily_exact']:
                print(f"      - 跨期用电 > 日累计：可能首尾读数跨越了换表周期")
            
            # 询问是否查看详细读数
            show_detail = input(f"\n   是否查看 {max_diff_item['room'].name} 的每日读数明细？(y/n): ").strip().lower()
            if show_detail == 'y':
                print_room_detail(max_diff_item['room'].id, start_date, end_date)
        
        # ===== 显示有漏抄的房间 =====
        missing_rooms = [item for item in room_results if item['status_counts'].get('missing', 0) > 0]
        if missing_rooms:
            print(f"\n📌 存在漏抄天数的房间（{len(missing_rooms)} 个）：")
            for item in missing_rooms[:10]:  # 只显示前10个
                print(f"   {item['room'].name}: 缺失 {item['status_counts']['missing']} 天")
            if len(missing_rooms) > 10:
                print(f"   ... 还有 {len(missing_rooms) - 10} 个房间")

if __name__ == '__main__':
    main()