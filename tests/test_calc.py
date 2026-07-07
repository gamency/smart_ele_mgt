"""
测试电费计算核心逻辑 - test_calc.py
"""
import pytest
from datetime import date, datetime, timedelta
from decimal import Decimal
from models import Room, MeterReading, MeterPoint, DailyStat, db
from utils.calc import (
    get_readings_for_date,
    get_last_valid_before,
    get_first_valid_after,
    get_cross_period_usage,
    recalculate_from_date,
    get_period_stats,
    get_building_stats
)

class TestCoreCalculations:
    """测试核心计算函数"""
    
    def test_get_readings_for_date_empty(self, db_session, sample_room):
        """测试获取空读数"""
        test_date = date(2024, 1, 1)
        readings = get_readings_for_date(sample_room.id, test_date)
        
        # 初始状态应该为空字典
        assert isinstance(readings, dict)
        assert len(readings) == 0
    
    def test_get_readings_for_date_with_data(self, db_session, sample_room_with_readings):
        """测试获取有数据的读数"""
        test_date = date(2024, 1, 1)
        readings = get_readings_for_date(sample_room_with_readings.id, test_date)
        
        # 应该返回7个点的读数
        assert isinstance(readings, dict)
        assert len(readings) == 7
        
        # 验证读数格式
        for point_id, value in readings.items():
            assert 1 <= point_id <= 7
            assert isinstance(value, (int, float))
            assert value >= 0
    
    def test_get_last_valid_before_with_data(self, db_session, sample_room_with_readings):
        """测试获取之前最近的有效读数（有数据）"""
        test_date = date(2024, 1, 3)  # 第3天
        
        last_date, last_point, last_value = get_last_valid_before(
            sample_room_with_readings.id, test_date
        )
        
        # 应该找到第2天的数据
        assert last_date == date(2024, 1, 2)
        assert last_point == 7  # 最后一个点
        assert last_value == 100 + 2 * 10 + 7  # 100 + 20 + 7 = 127
    
    def test_get_last_valid_before_no_data(self, db_session, sample_room):
        """测试获取之前最近的有效读数（无数据）"""
        test_date = date(2024, 1, 10)
        
        last_date, last_point, last_value = get_last_valid_before(
            sample_room.id, test_date
        )
        
        # 没有数据应该返回None
        assert last_date is None
        assert last_point is None
        assert last_value is None
    
    def test_get_first_valid_after_with_data(self, db_session, sample_room_with_readings):
        """测试获取之后最近的有效读数（有数据）"""
        test_date = date(2024, 1, 1)
        
        first_date, first_point, first_value = get_first_valid_after(
            sample_room_with_readings.id, test_date
        )
        
        # 应该找到第2天的数据
        assert first_date == date(2024, 1, 2)
        assert first_point == 1  # 第一个点
        assert first_value == 100 + 2 * 10 + 1  # 100 + 20 + 1 = 121
    
    def test_get_first_valid_after_no_data(self, db_session, sample_room):
        """测试获取之后最近的有效读数（无数据）"""
        test_date = date(2024, 1, 1)
        
        first_date, first_point, first_value = get_first_valid_after(
            sample_room.id, test_date
        )
        
        # 没有数据应该返回None
        assert first_date is None
        assert first_point is None
        assert first_value is None
    
    def test_get_cross_period_usage_strict_with_data(self, db_session, sample_room_with_readings):
        """测试严格跨期用电计算（有数据）"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 3)
        
        usage, first_info, last_info, days = get_cross_period_usage(
            sample_room_with_readings.id, start_date, end_date, strict=True
        )
        
        # 应该计算用电量
        assert usage is not None
        assert usage >= 0
        
        # 验证首尾信息
        assert isinstance(first_info, dict)
        assert 'date' in first_info
        assert 'point' in first_info
        assert 'value' in first_info
        
        assert isinstance(last_info, dict)
        assert 'date' in last_info
        assert 'point' in last_info
        assert 'value' in last_info
        
        # 验证天数
        assert days > 0
        
        # 具体计算验证
        # 第一天第一个点：100 + 1*10 + 1 = 111
        # 第三天最后一个点：100 + 3*10 + 7 = 137
        # 用电量：137 - 111 = 26
        expected_usage = (100 + 3*10 + 7) - (100 + 1*10 + 1)
        assert abs(usage - expected_usage) < 0.01
    
    def test_get_cross_period_usage_strict_no_data(self, db_session, sample_room):
        """测试严格跨期用电计算（无数据）"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        usage, first_info, last_info, days = get_cross_period_usage(
            sample_room.id, start_date, end_date, strict=True
        )
        
        # 没有数据应该返回None
        assert usage is None
        assert first_info is None
        assert last_info is None
        assert days == 0
    
    def test_get_cross_period_usage_extended(self, db_session, sample_room_with_readings):
        """测试扩展跨期用电计算"""
        start_date = date(2024, 1, 2)
        end_date = date(2024, 1, 2)
        
        usage, first_info, last_info, days = get_cross_period_usage(
            sample_room_with_readings.id, start_date, end_date, strict=False
        )
        
        # 扩展模式应该返回结果
        assert usage is not None
        assert usage >= 0
        assert isinstance(first_info, dict)
        assert isinstance(last_info, dict)
        assert days == 1
    
    def test_recalculate_from_date(self, db_session, sample_room_with_readings):
        """测试从指定日期重新计算"""
        recalc_date = date(2024, 1, 2)
        
        # 创建每日统计记录
        stat = DailyStat(
            room_id=sample_room_with_readings.id,
            stat_date=recalc_date,
            total_kwh=10.0,
            total_cost=10.0,
            status="complete"
        )
        db.session.add(stat)
        db.session.commit()
        
        # 重新计算
        result = recalculate_from_date(sample_room_with_readings.id, recalc_date)
        
        # 应该返回True表示成功
        assert result is True
        
        # 验证统计被更新
        updated_stat = DailyStat.query.filter_by(
            room_id=sample_room_with_readings.id,
            stat_date=recalc_date
        ).first()
        
        assert updated_stat is not None
        # 总用电量应该是第2天最后一个点减去第一个点
        # 第2天第一个点：100 + 2*10 + 1 = 121
        # 第2天最后一个点：100 + 2*10 + 7 = 127
        expected_kwh = 127 - 121
        assert abs(updated_stat.total_kwh - expected_kwh) < 0.01
    
    def test_get_period_stats(self, db_session, sample_room_with_readings):
        """测试获取期间统计"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 3)
        
        stats = get_period_stats(sample_room_with_readings.id, start_date, end_date)
        
        # 验证返回格式
        assert isinstance(stats, dict)
        
        # 验证必要字段
        required_fields = [
            'total_kwh', 'total_cost', 'exact_days',
            'estimated_days', 'missing_days', 'avg_daily_kwh'
        ]
        
        for field in required_fields:
            assert field in stats
        
        # 验证数据类型
        assert isinstance(stats['total_kwh'], (int, float))
        assert isinstance(stats['total_cost'], (int, float))
        assert isinstance(stats['exact_days'], int)
        assert isinstance(stats['estimated_days'], int)
        assert isinstance(stats['missing_days'], int)
        assert isinstance(stats['avg_daily_kwh'], (int, float))
        
        # 验证逻辑
        assert stats['total_kwh'] >= 0
        assert stats['total_cost'] >= 0
        assert stats['exact_days'] >= 0
        assert stats['estimated_days'] >= 0
        assert stats['missing_days'] >= 0
        if stats['total_kwh'] > 0:
            assert stats['avg_daily_kwh'] > 0
    
    def test_get_building_stats(self, db_session, sample_rooms):
        """测试获取楼栋统计"""
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 31)
        
        stats = get_building_stats(start_date, end_date)
        
        # 验证返回格式
        assert isinstance(stats, dict)
        
        # 验证必要字段
        required_fields = [
            'total_kwh', 'total_cost', 'room_count',
            'floor_stats', 'avg_kwh_per_room', 'avg_cost_per_room'
        ]
        
        for field in required_fields:
            assert field in stats
        
        # 验证数据类型
        assert isinstance(stats['total_kwh'], (int, float))
        assert isinstance(stats['total_cost'], (int, float))
        assert isinstance(stats['room_count'], int)
        assert isinstance(stats['floor_stats'], dict)
        assert isinstance(stats['avg_kwh_per_room'], (int, float))
        assert isinstance(stats['avg_cost_per_room'], (int, float))
        
        # 验证逻辑
        assert stats['room_count'] == len(sample_rooms)
        assert stats['total_kwh'] >= 0
        assert stats['total_cost'] >= 0
        
        # 验证楼层统计
        for floor, floor_stat in stats['floor_stats'].items():
            assert isinstance(floor, (int, str))
            assert isinstance(floor_stat, dict)
            assert 'room_count' in floor_stat
            assert 'total_kwh' in floor_stat
            assert 'total_cost' in floor_stat
    
    def test_calculate_daily_usage_single_day(self, db_session, sample_room_with_readings):
        """测试单日用电计算"""
        from utils.calc import calculate_daily_usage
        
        stat_date = date(2024, 1, 2)
        
        daily_usage = calculate_daily_usage(sample_room_with_readings.id, stat_date)
        
        # 验证返回格式
        assert isinstance(daily_usage, dict)
        
        # 验证必要字段
        required_fields = [
            'exact_kwh', 'estimated_kwh', 'total_kwh',
            'total_cost', 'status', 'estimation_note'
        ]
        
        for field in required_fields:
            assert field in daily_usage
        
        # 验证计算逻辑
        # 第2天第一个点：100 + 2*10 + 1 = 121
        # 第2天最后一个点：100 + 2*10 + 7 = 127
        expected_kwh = 127 - 121
        assert abs(daily_usage['exact_kwh'] - expected_kwh) < 0.01
        assert daily_usage['total_kwh'] == daily_usage['exact_kwh'] + daily_usage['estimated_kwh']
        assert daily_usage['total_cost'] == daily_usage['total_kwh'] * sample_room_with_readings.price_per_kwh
        assert daily_usage['status'] in ['complete', 'partial', 'estimated', 'missing']
    
    def test_calculate_daily_usage_missing_data(self, db_session, sample_room):
        """测试缺失数据的单日用电计算"""
        from utils.calc import calculate_daily_usage
        
        stat_date = date(2024, 1, 1)
        
        daily_usage = calculate_daily_usage(sample_room.id, stat_date)
        
        # 没有数据时应该返回估算或缺失状态
        assert daily_usage['status'] in ['estimated', 'missing']
        assert daily_usage['total_kwh'] >= 0
        assert daily_usage['total_cost'] >= 0
    
    def test_estimate_missing_readings(self, db_session, sample_room_with_readings):
        """测试缺失读数估算"""
        from utils.calc import estimate_missing_readings
        
        # 删除第2天的部分读数
        MeterReading.query.filter_by(
            room_id=sample_room_with_readings.id,
            reading_date=date(2024, 1, 2),
            point_id=4  # 删除第4个点
        ).delete()
        db.session.commit()
        
        # 估算缺失读数
        estimated = estimate_missing_readings(
            sample_room_with_readings.id,
            date(2024, 1, 2)
        )
        
        # 验证估算结果
        assert isinstance(estimated, dict)
        assert 4 in estimated  # 应该估算第4个点
        assert isinstance(estimated[4], (int, float))
        assert estimated[4] >= 0
    
    def test_get_room_daily_stats_range(self, db_session, sample_room_with_readings):
        """测试获取房间每日统计范围"""
        from utils.calc import get_room_daily_stats_range
        
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 3)
        
        stats_range = get_room_daily_stats_range(
            sample_room_with_readings.id,
            start_date,
            end_date
        )
        
        # 验证返回格式
        assert isinstance(stats_range, list)
        
        # 验证每天的数据
        for stat in stats_range:
            assert isinstance(stat, dict)
            assert 'date' in stat
            assert 'total_kwh' in stat
            assert 'total_cost' in stat
            assert 'status' in stat
            
            # 验证日期在范围内
            assert start_date <= stat['date'] <= end_date
    
    def test_get_building_daily_totals(self, db_session, sample_rooms):
        """测试获取楼栋每日总计"""
        from utils.calc import get_building_daily_totals
        
        # 为每个房间创建一些读数
        for i, room in enumerate(sample_rooms):
            for point_id in range(1, 8):
                reading = MeterReading(
                    room_id=room.id,
                    reading_date=date(2024, 1, 1),
                    point_id=point_id,
                    reading_value=100 + i * 10 + point_id,
                    updated_by="test_user"
                )
                db.session.add(reading)
        
        db.session.commit()
        
        # 获取楼栋每日总计
        daily_totals = get_building_daily_totals(date(2024, 1, 1), date(2024, 1, 1))
        
        # 验证返回格式
        assert isinstance(daily_totals, list)
        
        if daily_totals:
            for total in daily_totals:
                assert isinstance(total, dict)
                assert 'date' in total
                assert 'total_kwh' in total
                assert 'total_cost' in total
                assert 'room_count' in total
                
                # 验证数值
                assert total['total_kwh'] >= 0
                assert total['total_cost'] >= 0
                assert total['room_count'] == len(sample_rooms)
    
    def test_get_floor_daily_totals(self, db_session, sample_rooms):
        """测试获取楼层每日总计"""
        from utils.calc import get_floor_daily_totals
        
        # 为每个房间创建一些读数
        for i, room in enumerate(sample_rooms):
            for point_id in range(1, 8):
                reading = MeterReading(
                    room_id=room.id,
                    reading_date=date(2024, 1, 1),
                    point_id=point_id,
                    reading_value=100 + i * 10 + point_id,
                    updated_by="test_user"
                )
                db.session.add(reading)
        
        db.session.commit()
        
        # 获取楼层每日总计
        floor_totals = get_floor_daily_totals(date(2024, 1, 1))
        
        # 验证返回格式
        assert isinstance(floor_totals, dict)
        
        # 验证每个楼层的数据
        for floor, floor_data in floor_totals.items():
            assert isinstance(floor, (int, str))
            assert isinstance(floor_data, dict)
            assert 'total_kwh' in floor_data
            assert 'total_cost' in floor_data
            assert 'room_count' in floor_data
            
            # 验证数值
            assert floor_data['total_kwh'] >= 0
            assert floor_data['total_cost'] >= 0
            assert floor_data['room_count'] >= 0
    
    def test_get_period_comparison(self, db_session, sample_room_with_readings):
        """测试期间对比"""
        from utils.calc import get_period_comparison
        
        current_start = date(2024, 1, 1)
        current_end = date(2024, 1, 3)
        
        previous_start = date(2023, 12, 1)
        previous_end = date(2023, 12, 31)
        
        comparison = get_period_comparison(
            sample_room_with_readings.id,
            current_start, current_end,
            previous_start, previous_end
        )
        
        # 验证返回格式
        assert isinstance(comparison, dict)
        
        # 验证必要字段
        required_fields = [
            'current_period', 'previous_period',
            'kwh_change', 'cost_change',
            'change_percentage', 'avg_daily_change'
        ]
        
        for field in required_fields:
            assert field in comparison
        
        # 验证数据类型
        assert isinstance(comparison['current_period'], dict)
        assert isinstance(comparison['previous_period'], dict)
        assert isinstance(comparison['kwh_change'], (int, float))
        assert isinstance(comparison['cost_change'], (int, float))
        assert isinstance(comparison['change_percentage'], (int, float))
        assert isinstance(comparison['avg_daily_change'], (int, float))
    
    def test_validate_readings_sequence(self, db_session, sample_room):
        """测试读数序列验证"""
        from utils.calc import validate_readings_sequence
        
        # 创建正确的读数序列
        readings = {
            1: 100.0,
            2: 105.0,
            3: 110.0,
            4: 115.0,
            5: 120.0,
            6: 125.0,
            7: 130.0
        }
        
        # 验证正确序列
        is_valid, message = validate_readings_sequence(readings)
        assert is_valid is True
        assert message == ""
        
        # 创建错误的读数序列（递减）
        invalid_readings = {
            1: 130.0,
            2: 125.0,
            3: 120.0,
            4: 115.0,
            5: 110.0,
            6: 105.0,
            7: 100.0
        }
        
        # 验证错误序列
        is_valid, message = validate_readings_sequence(invalid_readings)
        assert is_valid is False
        assert "读数递减" in message or "序列错误" in message
        
        # 测试部分读数
        partial_readings = {
            1: 100.0,
            3: 110.0,
            5: 120.0
        }
        
        is_valid, message = validate_readings_sequence(partial_readings)
        # 部分读数可能有效，取决于具体实现
        assert isinstance(is_valid, bool)
        assert isinstance(message, str)
    
    def test_calculate_room_statistics(self, db_session, sample_room_with_readings):
        """测试房间统计计算"""
        from utils.calc import calculate_room_statistics
        
        start_date = date(2024, 1, 1)
        end_date = date(2024, 1, 3)
        
        statistics = calculate_room_statistics(
            sample_room_with_readings.id,
            start_date,
            end_date
        )
        
        # 验证返回格式
        assert isinstance(statistics, dict)
        
        # 验证统计字段
        stat_fields = [
            'total_kwh', 'total_days', 'exact_days',
            'estimated_days', 'missing_days',
            'max_daily_kwh', 'min_daily_kwh', 'avg_daily_kwh'
        ]
        
        for field in stat_fields:
            assert field in statistics
        
        # 验证数据类型
        assert isinstance(statistics['total_kwh'], (int, float))
        assert isinstance(statistics['total_days'], int)
        assert isinstance(statistics['exact_days'], int)
        assert isinstance(statistics['estimated_days'], int)
        assert isinstance(statistics['missing_days'], int)
        assert isinstance(statistics['max_daily_kwh'], (int, float))
        assert isinstance(statistics['min_daily_kwh'], (int, float))
        assert isinstance(statistics['avg_daily_kwh'], (int, float))
        
        # 验证逻辑关系
        assert statistics['total_days'] == statistics['exact_days'] + statistics['estimated_days'] + statistics['missing_days']
        if statistics['exact_days'] > 0:
            assert statistics['max_daily_kwh'] >= statistics['min_daily_kwh']
            assert statistics['avg_daily_kwh'] >= 0