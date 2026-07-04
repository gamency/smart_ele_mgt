
# ============================================================
# 在 routes/room.py 的 detail 路由中，准备 daily_data 时添加以下代码：
# ============================================================

# 点位映射：用于计算时段用电的相邻点位对
INTERVAL_PAIRS = [
    ('00_10', 1, 2, '00:00~10:00'),   # point_id 1 -> 2
    ('10_12', 2, 3, '10:00~12:00'),   # point_id 2 -> 3
    ('12_15', 3, 4, '12:00~15:00'),   # point_id 3 -> 4
    ('15_18', 4, 5, '15:00~18:00'),   # point_id 4 -> 5
    ('18_21', 5, 6, '18:00~21:00'),   # point_id 5 -> 6
    ('21_24', 6, 7, '21:00~24:00'),   # point_id 6 -> 7
]

# 在准备 daily_data 列表时，为每一天计算 interval_usage:
for day in daily_data:
    day['interval_usage'] = {}
    readings = day.get('readings', {})  # {point_id: value}

    for key, start_pt, end_pt, label in INTERVAL_PAIRS:
        start_val = readings.get(start_pt)
        end_val = readings.get(end_pt)

        # 只有当两个相邻点位都有读数时才计算差值
        if start_val is not None and end_val is not None:
            usage = round(end_val - start_val, 2)
            # 确保不为负数（电表倒转异常情况）
            day['interval_usage'][key] = max(usage, 0)
        else:
            day['interval_usage'][key] = None

# ⚠️ 重要：这个修改只影响表格展示，不影响以下计算逻辑：
# - stats.cross_kwh（跨期实际用电）
# - stats.total_kwh（日总累计）
# - stats.total_cost（日总累计电费）
# - 所有计费相关的计算
# 
# interval_usage 仅用于前端表格展示时段用电分布，不参与任何计费计算。
