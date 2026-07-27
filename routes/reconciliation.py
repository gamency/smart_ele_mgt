from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, session
from models import db, PowerCompanyDaily, PowerCompanyBill, Room, DailyStat, MeterReading, MeterPoint, ChangeLog
from utils.calc import get_daily_reconciliation, get_reconciliation_summary, get_readings_for_date
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_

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


# ==================== 辅助：获取当前操作人 ====================
def get_current_user():
    """获取当前操作人，优先从 session 获取，否则返回 system"""
    return session.get('username', 'system')


# ==================== 辅助：记录变更日志 ====================
def log_change(table_name, record_id, field_name, old_value, new_value, reason=''):
    """记录数据变更日志"""
    log = ChangeLog(
        table_name=table_name,
        record_id=record_id,
        field_name=field_name,
        old_value=str(old_value) if old_value is not None else '',
        new_value=str(new_value) if new_value is not None else '',
        changed_by=get_current_user(),
        reason=reason
    )
    db.session.add(log)


# ==================== 辅助：检测区间重叠 ====================
def find_overlapping_bills(start_date, end_date, exclude_id=None):
    """
    查找与给定区间重叠的所有账单记录
    返回重叠的账单列表
    """
    query = PowerCompanyBill.query.filter(
        or_(
            and_(PowerCompanyBill.period_start <= start_date, PowerCompanyBill.period_end >= start_date),
            and_(PowerCompanyBill.period_start <= end_date, PowerCompanyBill.period_end >= end_date),
            and_(PowerCompanyBill.period_start >= start_date, PowerCompanyBill.period_end <= end_date),
            and_(PowerCompanyBill.period_start <= start_date, PowerCompanyBill.period_end >= end_date)
        )
    )
    if exclude_id:
        query = query.filter(PowerCompanyBill.id != exclude_id)
    return query.all()


# ==================== 首页：逐日对账中心 ====================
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

    # 查询区间内的账单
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
                         bill_in_period=bill_in_period,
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


# ==================== 单日录入 ====================
@bp.route('/input', methods=['GET', 'POST'])
def input_daily():
    """录入/编辑供电局每日数据"""
    if request.method == 'POST':
        record_date = datetime.strptime(request.form.get('record_date'), '%Y-%m-%d').date()
        total_kwh = float(request.form.get('total_kwh', 0))
        note = request.form.get('note', '')

        existing = PowerCompanyDaily.query.filter_by(record_date=record_date).first()
        if existing:
            old_val = existing.total_kwh
            existing.total_kwh = total_kwh
            existing.note = note
            existing.updated_at = datetime.now()

            # 记录变更日志
            log_change('power_company_daily', existing.id, 'total_kwh', old_val, total_kwh, note)

            flash(f'{record_date} 供电局数据已更新', 'success')
        else:
            new_record = PowerCompanyDaily(
                record_date=record_date,
                total_kwh=total_kwh,
                note=note
            )
            db.session.add(new_record)
            db.session.flush()  # 获取 ID
            log_change('power_company_daily', new_record.id, 'total_kwh', None, total_kwh, '新建')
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


# ==================== 批量录入 ====================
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
                        old_val = existing.total_kwh
                        existing.total_kwh = total_kwh
                        log_change('power_company_daily', existing.id, 'total_kwh', old_val, total_kwh, '批量更新')
                    else:
                        new_record = PowerCompanyDaily(
                            record_date=current,
                            total_kwh=total_kwh
                        )
                        db.session.add(new_record)
                        db.session.flush()
                        log_change('power_company_daily', new_record.id, 'total_kwh', None, total_kwh, '批量新建')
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


# ==================== API：天详情 ====================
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


# ==================== API：删除单日数据 ====================
@bp.route('/api/delete/<date_str>', methods=['POST'])
def delete_daily(date_str):
    """删除某天的供电局数据"""
    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    record = PowerCompanyDaily.query.filter_by(record_date=date_obj).first()

    if record:
        log_change('power_company_daily', record.id, 'total_kwh', record.total_kwh, None, '删除')
        db.session.delete(record)
        db.session.commit()
        return jsonify({'status': 'ok', 'message': f'{date_str} 数据已删除'})

    return jsonify({'status': 'error', 'message': '记录不存在'}), 404


# ==================== 区间账单录入（增强版）====================
@bp.route('/bill_input', methods=['GET', 'POST'])
def bill_input():
    """录入/编辑供电局区间总账单 — 统一入口（增强版：支持重叠检测、修改日志）"""
    if request.method == 'POST':
        period_start = datetime.strptime(request.form.get('period_start'), '%Y-%m-%d').date()
        period_end = datetime.strptime(request.form.get('period_end'), '%Y-%m-%d').date()
        total_kwh = float(request.form.get('total_kwh', 0))
        total_amount = float(request.form.get('total_amount', 0))  # 新增
        note = request.form.get('note', '')
        bill_id = request.form.get('bill_id', type=int)

        # 参数校验
        if period_end < period_start:
            flash('结束日期不能早于开始日期！', 'danger')
            return redirect(url_for('reconciliation.bill_input'))

        # 查找是否已有该区间账单
        if bill_id:
            existing = PowerCompanyBill.query.get(bill_id)
        else:
            existing = PowerCompanyBill.query.filter(
                PowerCompanyBill.period_start == period_start,
                PowerCompanyBill.period_end == period_end
            ).first()

        if existing:
            # 更新已有记录
            old_kwh = existing.total_kwh
            old_start = existing.period_start
            old_end = existing.period_end

            existing.period_start = period_start
            existing.period_end = period_end
            existing.total_kwh = total_kwh
            existing.note = note
            existing.updated_at = datetime.now()
            existing.updated_by = get_current_user()
            existing.edit_count = (existing.edit_count or 0) + 1

            # 记录变更日志
            if old_kwh != total_kwh:
                log_change('power_company_bills', existing.id, 'total_kwh', old_kwh, total_kwh, note)
            if old_start != period_start or old_end != period_end:
                log_change('power_company_bills', existing.id, 'period', 
                          f'{old_start}~{old_end}', f'{period_start}~{period_end}', note)

            db.session.commit()
            flash(f'{period_start} 至 {period_end} 账单已更新（第{existing.edit_count}次修改）', 'success')
        else:
            # 新建记录
            # 检测重叠区间
            overlapping = find_overlapping_bills(period_start, period_end)

            bill = PowerCompanyBill(
                period_start=period_start,
                period_end=period_end,
                total_kwh=total_kwh,
                note=note,
                updated_by=get_current_user(),
                edit_count=0
            )
            db.session.add(bill)
            db.session.flush()
            log_change('power_company_bills', bill.id, 'total_kwh', None, total_kwh, '新建区间账单')
            db.session.commit()

            if overlapping:
                overlap_info = '、'.join([f'{b.period_start}~{b.period_end}({b.total_kwh}度)' for b in overlapping])
                flash(f'账单已录入，但检测到与以下区间重叠：{overlap_info}。请注意核对数据一致性。', 'warning')
            else:
                flash(f'{period_start} 至 {period_end} 账单已录入', 'success')

        return redirect(url_for('reconciliation.bill_history'))

    # GET：预填充编辑数据
    edit_id = request.args.get('edit', type=int)
    edit_bill = None
    if edit_id:
        edit_bill = PowerCompanyBill.query.get(edit_id)

    # 检测当前即将录入的区间是否有重叠
    prefill_start = request.args.get('start')
    prefill_end = request.args.get('end')
    overlap_warning = None
    if prefill_start and prefill_end:
        try:
            ps = datetime.strptime(prefill_start, '%Y-%m-%d').date()
            pe = datetime.strptime(prefill_end, '%Y-%m-%d').date()
            overlaps = find_overlapping_bills(ps, pe, exclude_id=edit_id)
            if overlaps:
                overlap_warning = overlaps
        except:
            pass

    return render_template('bill_input.html',
                         edit_bill=edit_bill,
                         overlap_warning=overlap_warning)


# ==================== 区间账单历史总表（新增核心页面）====================
@bp.route('/bill_history')
def bill_history():
    """
    供电局区间录入历史总表
    展示所有提交过的时段、录入电量、录入时间、操作人、是否修改过
    """
    # 排序参数
    sort_by = request.args.get('sort', 'period_start_desc')

    # 筛选参数
    filter_start = request.args.get('filter_start')
    filter_end = request.args.get('filter_end')
    filter_modified = request.args.get('filter_modified')  # 'yes' 只显示修改过的

    query = PowerCompanyBill.query

    # 日期筛选
    if filter_start:
        try:
            fs = datetime.strptime(filter_start, '%Y-%m-%d').date()
            query = query.filter(PowerCompanyBill.period_end >= fs)
        except:
            pass
    if filter_end:
        try:
            fe = datetime.strptime(filter_end, '%Y-%m-%d').date()
            query = query.filter(PowerCompanyBill.period_start <= fe)
        except:
            pass

    # 只显示修改过的
    if filter_modified == 'yes':
        query = query.filter(PowerCompanyBill.edit_count > 0)

    # 排序
    if sort_by == 'period_start_desc':
        query = query.order_by(PowerCompanyBill.period_start.desc())
    elif sort_by == 'period_start_asc':
        query = query.order_by(PowerCompanyBill.period_start.asc())
    elif sort_by == 'input_date_desc':
        query = query.order_by(PowerCompanyBill.input_date.desc())
    elif sort_by == 'total_kwh_desc':
        query = query.order_by(PowerCompanyBill.total_kwh.desc())

    bills = query.all()

    # 为每个账单计算：重叠区间数量、对应 daily 求和
    bill_details = []
    for bill in bills:
        # 查找重叠的账单
        overlaps = find_overlapping_bills(bill.period_start, bill.period_end, exclude_id=bill.id)

        # 计算对应日期的 daily 求和
        daily_records = PowerCompanyDaily.query.filter(
            PowerCompanyDaily.record_date >= bill.period_start,
            PowerCompanyDaily.record_date <= bill.period_end
        ).all()
        daily_sum = round(sum(d.total_kwh for d in daily_records), 2)
        daily_count = len(daily_records)
        total_days = (bill.period_end - bill.period_start).days + 1

        # 查询修改日志
        logs = ChangeLog.query.filter(
            ChangeLog.table_name == 'power_company_bills',
            ChangeLog.record_id == bill.id
        ).order_by(ChangeLog.changed_at.desc()).all()

        bill_details.append({
            'bill': bill,
            'overlaps': overlaps,
            'daily_sum': daily_sum,
            'daily_count': daily_count,
            'total_days': total_days,
            'daily_complete': daily_count == total_days,
            'logs': logs,
            'has_overlap': len(overlaps) > 0
        })

    return render_template('bill_history.html',
                         bill_details=bill_details,
                         sort_by=sort_by,
                         filter_start=filter_start,
                         filter_end=filter_end,
                         filter_modified=filter_modified)


# ==================== API：删除区间账单 ====================
@bp.route('/api/bill_delete/<int:bill_id>', methods=['POST'])
def delete_bill(bill_id):
    """删除区间账单"""
    bill = PowerCompanyBill.query.get_or_404(bill_id)

    log_change('power_company_bills', bill.id, 'total_kwh', 
              bill.total_kwh, None, f'删除账单 {bill.period_start}~{bill.period_end}')

    db.session.delete(bill)
    db.session.commit()

    return jsonify({'status': 'ok', 'message': f'账单 {bill.period_start}~{bill.period_end} 已删除'})


# ==================== API：获取账单修改日志 ====================
@bp.route('/api/bill_logs/<int:bill_id>')
def bill_logs(bill_id):
    """获取某条账单的完整修改日志"""
    logs = ChangeLog.query.filter(
        ChangeLog.table_name == 'power_company_bills',
        ChangeLog.record_id == bill_id
    ).order_by(ChangeLog.changed_at.asc()).all()

    return jsonify({
        'bill_id': bill_id,
        'logs': [{
            'field': l.field_name,
            'old': l.old_value,
            'new': l.new_value,
            'by': l.changed_by,
            'at': l.changed_at.strftime('%Y-%m-%d %H:%M:%S'),
            'reason': l.reason
        } for l in logs]
    })
