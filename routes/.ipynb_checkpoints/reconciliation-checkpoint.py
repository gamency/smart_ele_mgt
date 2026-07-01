from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from models import db, PowerCompanyDaily, Room, DailyStat, MeterReading, MeterPoint
from utils.calc import get_daily_reconciliation, get_reconciliation_summary, get_readings_for_date
from datetime import datetime, timedelta

bp = Blueprint('reconciliation', __name__, url_prefix='/reconciliation')

@bp.route('/')
def index():
    """供电局逐日对账中心"""
    period = request.args.get('period', 'month')
    today = datetime.now().date()
    
    # 和首页完全一致的时间范围计算
    if period == 'today':
        start = end = today
    elif period == 'week':
        start = today - timedelta(days=today.weekday())
        end = today
    elif period == 'month':
        start = today.replace(day=1)
        end = today
    elif period == 'last_month':
        last_month = today.replace(day=1) - timedelta(days=1)
        start = last_month.replace(day=1)
        end = last_month
    else:
        start = datetime.strptime(request.args.get('start', today.strftime('%Y-%m-%d')), '%Y-%m-%d').date()
        end = datetime.strptime(request.args.get('end', today.strftime('%Y-%m-%d')), '%Y-%m-%d').date()
    
    # 获取阈值配置（默认5%）
    threshold_pct = float(request.args.get('threshold', 5.0))
    
    # 逐日对账数据
    daily_data = get_daily_reconciliation(start, end, threshold_pct)
    
    # 汇总统计
    summary = get_reconciliation_summary(start, end, threshold_pct)
    
    # 图表数据准备
    labels = [d['date_str'] for d in daily_data]
    pc_values = [d['pc_kwh'] if d['pc_kwh'] is not None else None for d in daily_data]
    exact_values = [d['exact_kwh'] if d['exact_kwh'] is not None else None for d in daily_data]
    total_values = [d['total_kwh'] if d['total_kwh'] is not None else None for d in daily_data]
    diff_values = [d['diff'] if d['diff'] is not None else 0 for d in daily_data]
    
    # 状态颜色映射（用于图表高亮）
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
        
        # 检查是否已存在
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
        
        # 返回来源页面或默认返回对账中心
        next_url = request.form.get('next', url_for('reconciliation.index'))
        return redirect(next_url)
    
    # GET：显示录入表单，支持预填日期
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
    
    # 生成日期列表
    date_list = []
    current = s
    while current <= e:
        existing = PowerCompanyDaily.query.filter_by(record_date=current).first()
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
    """API：获取某天详细对账数据（下钻）"""
    date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    
    # 供电局数据
    pc = PowerCompanyDaily.query.filter_by(record_date=date_obj).first()
    
    # 各户数据
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    room_details = []
    
    for r in rooms:
        stat = DailyStat.query.filter_by(room_id=r.id, stat_date=date_obj).first()
        readings = get_readings_for_date(r.id, date_obj)
        
        # 获取读数点位的名称
        reading_details = []
        points = MeterPoint.query.order_by(MeterPoint.sort_order).all()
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