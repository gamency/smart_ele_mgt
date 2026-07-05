from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from models import db, PowerCompanyDaily, PowerCompanyBill, Room, DailyStat, MeterReading, MeterPoint
from utils.calc import get_daily_reconciliation, get_reconciliation_summary, get_readings_for_date
from datetime import datetime, timedelta
from sqlalchemy import func

bp = Blueprint('reconciliation', __name__, url_prefix='/reconciliation')


def get_period_dates(period, request_obj):
    """统一处理周期参数"""
    today = datetime.now().date()

    if period == 'today':
        return today, today
    elif period == 'week':
        return today - timedelta(days=today.weekday()), today
    elif period == 'month':
        return today.replace(day=1), today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        return last_month.replace(day=1), last_month
    else:
        start = datetime.strptime(
            request_obj.args.get('start', today.strftime('%Y-%m-%d')), 
            '%Y-%m-%d'
        ).date()
        end = datetime.strptime(
            request_obj.args.get('end', today.strftime('%Y-%m-%d')), 
            '%Y-%m-%d'
        ).date()
        return start, end


@bp.route('/')
def index():
    """供电局逐日对账中心 - 优化版"""
    period = request.args.get('period', 'month')
    start, end = get_period_dates(period, request)
    today = datetime.now().date()

    threshold_pct = float(request.args.get('threshold', 5.0))

    # 逐日对账数据（已优化为批量查询）
    daily_data = get_daily_reconciliation(start, end, threshold_pct)

    # 汇总统计
    summary = get_reconciliation_summary(start, end, threshold_pct)

    # 添加：查询区间内的账单
    bill_in_period = PowerCompanyBill.query.filter(
        PowerCompanyBill.period_start <= start,
        PowerCompanyBill.period_end >= end
    ).first()

    # 图表数据准备
    labels = [d['date_str'] for d in daily_data]
    pc_values = [d['pc_kwh'] if d['pc_kwh'] is not None else None for d in daily_data]
    exact_values = [d['exact_kwh'] if d['exact_kwh'] is not None else None for d in daily_data]
    total_values = [d['total_kwh'] if d['total_kwh'] is not None else None for d in daily_data]
    diff_values = [d['diff'] if d['diff'] is not None else 0 for d in daily_data]

    status_colors = []
    for d in daily_data:
        if d['status'] == 'normal':
            status_colors.append('rgba(46, 204, 113, 0.3)')
        elif d['status'] == 'warning':
            status_colors.append('rgba(243, 156, 18, 0.3)')
        elif d['status'] == 'danger':
            status_colors.append('rgba(231, 76, 60, 0.3)')
        else:
            status_colors.append('rgba(200, 200, 200, 0.1)')

    return render_template('reconciliation.html',
                         daily_data=daily_data,
                         summary=summary,
                         bill_in_period=bill_in_period,  # 新增
                         labels=labels,
                         pc_values=pc_values,
                         exact_values=exact_values,
                         total_values=total_values,
                         diff_values=diff_values,
                         status_colors=status_colors,
                         start=start,
                         end=end,
                         period=period,
                         threshold_pct=threshold_pct,
                         today=today)

@bp.route('/input', methods=['GET', 'POST'])
def input_daily():
    """录入/编辑供电局每日数据"""
    if request.method == 'POST':
        record_date = datetime.strptime(request.form.get('record_date'), '%Y-%m-%d').date()
        total_kwh = float(request.form.get('total_kwh', 0))
        note = request.form.get('note', '')

        existing = PowerCompanyDaily.query.filter_by(record_date=record_date).first()
        if existing:
            existing.total_kwh = total_kwh
            existing.note = note
            existing.updated_at = datetime.now()
            flash(f'{record_date} 供电局数据已更新', 'success')
        else:
            new_record = PowerCompanyDaily(
                record_date=record_date,
                total_kwh=total_kwh,
                note=note
            )
            db.session.add(new_record)
            flash(f'{record_date} 供电局数据已录入', 'success')

        db.session.commit()

        next_url = request.form.get('next', url_for('reconciliation.index'))
        return redirect(next_url)

    prefill_date = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    existing = PowerCompanyDaily.query.filter_by(
        record_date=datetime.strptime(prefill_date, '%Y-%m-%d').date()
    ).first()

    return render_template('reconciliation_input.html',
                         prefill_date=prefill_date,
                         existing=existing)


@bp.route('/batch_input', methods=['GET', 'POST'])
def batch_input():
    """批量录入供电局数据"""
    if request.method == 'POST':
        start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()

        count = 0
        current = start_date
        while current <= end_date:
            field_name = f'kwh_{current.strftime("%Y%m%d")}'
            kwh_str = request.form.get(field_name, '').strip()

            if kwh_str:
                try:
                    total_kwh = float(kwh_str)
                    existing = PowerCompanyDaily.query.filter_by(record_date=current).first()
                    if existing:
                        existing.total_kwh = total_kwh
                    else:
                        new_record = PowerCompanyDaily(
                            record_date=current,
                            total_kwh=total_kwh
                        )
                        db.session.add(new_record)
                    count += 1
                except ValueError:
                    pass

            current += timedelta(days=1)

        db.session.commit()
        flash(f'成功录入/更新 {count} 天数据', 'success')
        return redirect(url_for('reconciliation.index'))

    # GET：显示批量录入表单
    start_date = request.args.get('start', datetime.now().strftime('%Y-%m-%d'))
    end_date = request.args.get('end', datetime.now().strftime('%Y-%m-%d'))

    try:
        s = datetime.strptime(start_date, '%Y-%m-%d').date()
        e = datetime.strptime(end_date, '%Y-%m-%d').date()
    except:
        s = e = datetime.now().date()

    # ==================== 优化：批量查询已有数据 ====================
    existing_records = PowerCompanyDaily.query.filter(
        PowerCompanyDaily.record_date >= s,
        PowerCompanyDaily.record_date <= e
    ).all()
    existing_map = {r.record_date: r for r in existing_records}

    date_list = []
    current = s
    while current <= e:
        existing = existing_map.get(current)
        date_list.append({
            'date': current,
            'date_str': current.strftime('%Y-%m-%d'),
            'field_name': f'kwh_{current.strftime("%Y%m%d")}',
            'existing': existing.total_kwh if existing else None
        })
        current += timedelta(days=1)

    return render_template('reconciliation_batch.html',
                         date_list=date_list,
                         start_date=s,
                         end_date=e)


@bp.route('/api/day_detail/<date_str>')
def day_detail(date_str):
    """API：获取某天详细对账数据（下钻）- 优化版"""
    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()

    # 供电局数据
    pc = PowerCompanyDaily.query.filter_by(record_date=date_obj).first()

    # ==================== 优化：批量获取所有房间数据 ====================
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    room_ids = [r.id for r in rooms]

    # 1次查询获取所有房间的 DailyStat
    all_stats = DailyStat.query.filter(
        DailyStat.room_id.in_(room_ids),
        DailyStat.stat_date == date_obj
    ).all()
    stat_map = {s.room_id: s for s in all_stats}

    # 1次查询获取所有房间的 MeterReading
    all_readings = MeterReading.query.filter(
        MeterReading.room_id.in_(room_ids),
        MeterReading.reading_date == date_obj
    ).all()
    readings_map = {}
    for r in all_readings:
        if r.room_id not in readings_map:
            readings_map[r.room_id] = {}
        readings_map[r.room_id][r.point_id] = r.reading_value

    # 1次查询获取所有点位
    points = MeterPoint.query.order_by(MeterPoint.sort_order).all()

    room_details = []
    for r in rooms:
        stat = stat_map.get(r.id)
        readings = readings_map.get(r.id, {})

        reading_details = []
        for pt in points:
            val = readings.get(pt.id)
            reading_details.append({
                'point_name': pt.point_name,
                'value': val if val is not None else '-'
            })

        room_details.append({
            'room_id': r.id,
            'name': r.name,
            'floor': r.floor,
            'room_type': r.room_type,
            'exact_kwh': stat.exact_kwh if stat else 0,
            'estimated_kwh': stat.estimated_kwh if stat else 0,
            'total_kwh': stat.total_kwh if stat else 0,
            'status': stat.status if stat else 'missing',
            'readings': reading_details,
            'note': stat.estimation_note if stat else ''
        })

    return jsonify({
        'date': date_str,
        'pc_kwh': pc.total_kwh if pc else None,
        'exact_total': sum(d['exact_kwh'] for d in room_details),
        'total_total': sum(d['total_kwh'] for d in room_details),
        'rooms': room_details
    })


@bp.route('/api/delete/<date_str>', methods=['POST'])
def delete_daily(date_str):
    """删除某天的供电局数据"""
    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    record = PowerCompanyDaily.query.filter_by(record_date=date_obj).first()

    if record:
        db.session.delete(record)
        db.session.commit()
        return jsonify({'status': 'ok', 'message': f'{date_str} 数据已删除'})

    return jsonify({'status': 'error', 'message': '记录不存在'}), 404

# ==================== 统一入口：录入区间总账单 ====================
@bp.route('/bill_input', methods=['GET', 'POST'])
def bill_input():
    """录入/编辑供电局区间总账单 — 统一入口"""
    if request.method == 'POST':
        period_start = datetime.strptime(request.form.get('period_start'), '%Y-%m-%d').date()
        period_end = datetime.strptime(request.form.get('period_end'), '%Y-%m-%d').date()
        total_kwh = float(request.form.get('total_kwh', 0))
        note = request.form.get('note', '')

        # 查找是否已有该区间账单
        existing = PowerCompanyBill.query.filter(
            PowerCompanyBill.period_start == period_start,
            PowerCompanyBill.period_end == period_end
        ).first()

        if existing:
            existing.total_kwh = total_kwh
            existing.note = note
            flash(f'{period_start} 至 {period_end} 账单已更新', 'success')
        else:
            bill = PowerCompanyBill(
                period_start=period_start,
                period_end=period_end,
                total_kwh=total_kwh,
                note=note
            )
            db.session.add(bill)
            flash(f'{period_start} 至 {period_end} 账单已录入', 'success')

        db.session.commit()
        return redirect(url_for('reconciliation.index'))

    return render_template('bill_input.html')
