from datetime import timedelta
from models import DailyStat

def get_recent_complete_days(room_id, target_date, days=7):
    """获取近N天完整抄表日的数据"""
    stats = []
    for i in range(1, days+1):
        d = target_date - timedelta(days=i)
        stat = DailyStat.query.filter_by(room_id=room_id, stat_date=d).first()
        if stat and stat.status == 'complete':
            stats.append(stat)
    return stats

def conservative_estimate(room_id, missing_date):
    """
    保守估算：宁多勿少
    1. 优先用跨日差值（前后都有读数）
    2. 如果跨日差值 < 近7天均值，用近7天均值
    3. 如果连7天数据都没有，用近7天最大值保底
    """
    recent = get_recent_complete_days(room_id, missing_date, 7)
    
    if not recent:
        return 0, "无近期数据，无法估算"
    
    recent_values = [s.total_kwh for s in recent]
    avg = sum(recent_values) / len(recent_values)
    max_val = max(recent_values)
    
    # 跨日差值在calc.py里计算，这里提供策略选择
    # 返回建议用哪个值
    suggested = max(avg, max_val * 0.8)  # 保底用最大值的80%或均值，取高
    
    return round(suggested, 2), f"近7天均值{round(avg,2)}，最大值{max_val}，建议用{suggested}"