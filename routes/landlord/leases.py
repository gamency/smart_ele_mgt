"""
租约管理路由
"""

from flask import render_template, request, jsonify, redirect, url_for, flash
from datetime import datetime, date, timedelta
from sqlalchemy import and_
from models import db, Room, Tenant, Lease, RentPayment
from . import bp

@bp.route('/leases')
def lease_list():
    """租约列表"""
    status = request.args.get('status', 'all')
    search = request.args.get('search', '')
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    query = Lease.query.join(Room).join(Tenant)
    
    if status != 'all':
        query = query.filter(Lease.status == status)
    
    if search:
        from sqlalchemy import or_
        query = query.filter(or_(
            Room.name.contains(search),
            Tenant.name.contains(search),
            Tenant.phone.contains(search),
            Lease.contract_number.contains(search)
        ))
    
    leases = query.order_by(Lease.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('landlord/leases.html',
        leases=leases,
        status=status,
        search=search
    )

@bp.route('/leases/<int:lease_id>')
def lease_detail(lease_id):
    """租约详情"""
    lease = Lease.query.get_or_404(lease_id)
    
    # 获取租金支付记录
    payments = RentPayment.query.filter_by(lease_id=lease_id).order_by(
        RentPayment.payment_date.desc()
    ).all()
    
    # 计算支付统计
    total_paid = sum(p.amount for p in payments if p.status == 'paid')
    total_overdue = sum(p.amount for p in payments if p.status == 'overdue')
    
    # 获取水电费记录
    from models import UtilityBill
    utility_bills = UtilityBill.query.filter_by(lease_id=lease_id).order_by(
        UtilityBill.bill_date.desc()
    ).all()
    
    return render_template('landlord/lease_detail.html',
        lease=lease,
        payments=payments,
        total_paid=total_paid,
        total_overdue=total_overdue,
        utility_bills=utility_bills
    )

@bp.route('/leases/create', methods=['GET', 'POST'])
def lease_create():
    """创建新租约"""
    if request.method == 'POST':
        try:
            # 获取表单数据
            room_id = request.form['room_id']
            tenant_id = request.form['tenant_id']
            start_date = datetime.strptime(request.form['start_date'], '%Y-%m-%d').date()
            
            # 处理结束日期（可选）
            end_date_str = request.form.get('end_date')
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else None
            
            # 检查房间是否可出租
            room = Room.query.get(room_id)
            if room.current_lease:
                flash(f'房间 {room.name} 已被出租，无法创建新租约', 'danger')
                return redirect(url_for('landlord.lease_create'))
            
            # 生成合同编号
            contract_number = generate_contract_number()
            
            # 创建租约
            lease = Lease(
                room_id=room_id,
                tenant_id=tenant_id,
                start_date=start_date,
                end_date=end_date,
                contract_number=contract_number,
                rent_amount=float(request.form['rent_amount']),
                deposit_amount=float(request.form['deposit_amount']),
                management_fee=float(request.form.get('management_fee', 0)),
                water_price=float(request.form.get('water_price', 0)),
                electricity_price=float(request.form.get('electricity_price', room.price_per_kwh)),
                payment_day=int(request.form.get('payment_day', 1)),
                late_fee_rate=float(request.form.get('late_fee_rate', 0.05)),
                notes=request.form.get('notes', '')
            )
            
            db.session.add(lease)
            db.session.commit()
            
            flash(f'租约创建成功，合同编号: {contract_number}', 'success')
            return redirect(url_for('landlord.lease_detail', lease_id=lease.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'创建租约失败: {str(e)}', 'danger')
    
    # GET请求：显示表单
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    tenants = Tenant.query.order_by(Tenant.name).all()
    
    return render_template('landlord/lease_form.html',
        lease=None,
        rooms=rooms,
        tenants=tenants,
        today=date.today()
    )

@bp.route('/leases/<int:lease_id>/edit', methods=['GET', 'POST'])
def lease_edit(lease_id):
    """编辑租约"""
    lease = Lease.query.get_or_404(lease_id)
    
    if request.method == 'POST':
        try:
            # 更新租约信息
            lease.rent_amount = float(request.form['rent_amount'])
            lease.deposit_amount = float(request.form['deposit_amount'])
            lease.management_fee = float(request.form.get('management_fee', 0))
            lease.water_price = float(request.form.get('water_price', 0))
            lease.electricity_price = float(request.form.get('electricity_price', lease.room.price_per_kwh))
            lease.payment_day = int(request.form.get('payment_day', 1))
            lease.late_fee_rate = float(request.form.get('late_fee_rate', 0.05))
            
            # 更新租期
            start_date = datetime.strptime(request.form['start_date'], '%Y-%m-%d').date()
            lease.start_date = start_date
            
            end_date_str = request.form.get('end_date')
            lease.end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else None
            
            lease.notes = request.form.get('notes', '')
            lease.updated_at = datetime.now()
            
            db.session.commit()
            flash('租约信息更新成功', 'success')
            return redirect(url_for('landlord.lease_detail', lease_id=lease.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'更新租约信息失败: {str(e)}', 'danger')
    
    # GET请求：显示表单
    return render_template('landlord/lease_form.html',
        lease=lease,
        rooms=[lease.room],
        tenants=[lease.tenant],
        today=date.today()
    )

@bp.route('/leases/<int:lease_id>/terminate', methods=['POST'])
def lease_terminate(lease_id):
    """终止租约"""
    lease = Lease.query.get_or_404(lease_id)
    
    if lease.status != 'active':
        flash('只能终止活跃的租约', 'danger')
        return redirect(url_for('landlord.lease_detail', lease_id=lease_id))
    
    try:
        lease.status = 'terminated'
        lease.updated_at = datetime.now()
        
        # 添加终止备注
        termination_reason = request.form.get('termination_reason', '')
        if termination_reason:
            lease.notes = f"{lease.notes}\n\n终止原因: {termination_reason}"
        
        db.session.commit()
        flash('租约已终止', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'终止租约失败: {str(e)}', 'danger')
    
    return redirect(url_for('landlord.lease_detail', lease_id=lease_id))

@bp.route('/leases/<int:lease_id>/renew', methods=['POST'])
def lease_renew(lease_id):
    """续租"""
    lease = Lease.query.get_or_404(lease_id)
    
    if lease.status != 'active':
        flash('只能续租活跃的租约', 'danger')
        return redirect(url_for('landlord.lease_detail', lease_id=lease_id))
    
    try:
        # 获取续租参数
        renewal_months = int(request.form.get('renewal_months', 12))
        new_rent = float(request.form.get('new_rent', lease.rent_amount))
        
        # 计算新结束日期
        if lease.end_date:
            from dateutil.relativedelta import relativedelta
            new_end_date = lease.end_date + relativedelta(months=renewal_months)
        else:
            new_end_date = date.today() + relativedelta(months=renewal_months)
        
        # 更新租约
        lease.end_date = new_end_date
        lease.rent_amount = new_rent
        lease.updated_at = datetime.now()
        
        # 添加续租备注
        renewal_notes = request.form.get('renewal_notes', '')
        if renewal_notes:
            lease.notes = f"{lease.notes}\n\n续租备注: {renewal_notes}"
        
        db.session.commit()
        flash(f'租约已续租至 {new_end_date}', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'续租失败: {str(e)}', 'danger')
    
    return redirect(url_for('landlord.lease_detail', lease_id=lease_id))

@bp.route('/api/rooms/available')
def api_available_rooms():
    """获取可出租房间API"""
    rooms = Room.query.filter_by(status='active').all()
    
    available_rooms = []
    for room in rooms:
        if not room.current_lease:
            available_rooms.append({
                'id': room.id,
                'name': room.name,
                'floor': room.floor,
                'monthly_rent': room.monthly_rent,
                'deposit_standard': room.deposit_standard,
                'area': room.area
            })
    
    return jsonify(available_rooms)

def generate_contract_number():
    """生成合同编号"""
    today = date.today()
    year_month = today.strftime('%Y%m')
    
    # 查找当月的合同数量
    count = Lease.query.filter(
        Lease.contract_number.like(f'HT{year_month}%')
    ).count()
    
    return f'HT{year_month}{count+1:04d}'
