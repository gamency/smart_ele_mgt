#!/usr/bin/env python3
"""
房东管理路由模块
处理租约、租客、租金、费用等房东管理功能
"""

import os
import sys

# 创建landlord路由目录
landlord_dir = '/mnt/ai-storage/eletric_statistics/routes/landlord'
os.makedirs(landlord_dir, exist_ok=True)

# 创建__init__.py
init_content = '''"""
房东管理路由模块
"""

from flask import Blueprint

bp = Blueprint('landlord', __name__, url_prefix='/landlord')

# 导入路由
from . import tenants, leases, payments, expenses, dashboard, settlements
'''

with open(os.path.join(landlord_dir, '__init__.py'), 'w') as f:
    f.write(init_content)

# 创建dashboard.py
dashboard_content = '''"""
房东仪表板路由
提供整体收支状况、出租率等关键指标
"""

from flask import render_template, request, jsonify
from datetime import datetime, date, timedelta
from models import db, Room, Lease, RentPayment, Expense, ExpenseCategory, Tenant
from utils.calc import get_building_daily_total
from . import bp

@bp.route('/')
@bp.route('/dashboard')
def dashboard():
    """房东仪表板 - 整体收支状况"""
    # 获取当前时间
    today = date.today()
    current_month = today.replace(day=1)
    last_month = (current_month - timedelta(days=1)).replace(day=1)
    
    # 房间统计
    total_rooms = Room.query.filter_by(status='active').count()
    occupied_rooms = Room.query.join(Lease).filter(
        Lease.status == 'active',
        Lease.end_date >= today
    ).distinct().count()
    
    occupancy_rate = round((occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0, 1)
    
    # 本月收入统计
    rent_income = db.session.query(db.func.sum(RentPayment.amount)).filter(
        RentPayment.payment_date >= current_month,
        RentPayment.payment_date < current_month + timedelta(days=32),
        RentPayment.status == 'paid'
    ).scalar() or 0
    
    # 本月支出统计
    public_expenses = db.session.query(db.func.sum(Expense.amount)).filter(
        Expense.expense_date >= current_month,
        Expense.expense_date < current_month + timedelta(days=32),
        Expense.room_id.is_(None),  # 公共支出
        Expense.status == 'paid'
    ).scalar() or 0
    
    maintenance_expenses = db.session.query(db.func.sum(Expense.amount)).filter(
        Expense.expense_date >= current_month,
        Expense.expense_date < current_month + timedelta(days=32),
        Expense.category.has(ExpenseCategory.type == 'maintenance'),
        Expense.status == 'paid'
    ).scalar() or 0
    
    total_expense = public_expenses + maintenance_expenses
    
    # 计算净收入
    monthly_net_income = rent_income - total_expense
    
    # 获取最近7天收入趋势
    income_trend = get_income_trend(7)
    
    # 获取支出分类统计
    expense_by_category = get_expense_by_category(current_month)
    
    # 获取即将到期的租约
    expiring_leases = Lease.query.filter(
        Lease.status == 'active',
        Lease.end_date >= today,
        Lease.end_date <= today + timedelta(days=30)
    ).order_by(Lease.end_date).limit(5).all()
    
    # 获取逾期未付租金
    overdue_payments = get_overdue_payments()
    
    return render_template('landlord/dashboard.html',
        today=today,
        total_rooms=total_rooms,
        occupied_rooms=occupied_rooms,
        occupancy_rate=occupancy_rate,
        monthly_income=rent_income,
        rent_income=rent_income,
        monthly_expense=total_expense,
        public_expense=public_expenses,
        maintenance_expense=maintenance_expenses,
        monthly_net_income=monthly_net_income,
        income_trend=income_trend,
        expense_by_category=expense_by_category,
        expiring_leases=expiring_leases,
        overdue_payments=overdue_payments
    )

@bp.route('/api/income-trend')
def api_income_trend():
    """获取收入趋势数据API"""
    days = request.args.get('days', 30, type=int)
    trend_data = get_income_trend(days)
    return jsonify(trend_data)

@bp.route('/api/expense-analysis')
def api_expense_analysis():
    """获取支出分析数据API"""
    months = request.args.get('months', 6, type=int)
    analysis_data = get_expense_analysis(months)
    return jsonify(analysis_data)

@bp.route('/api/occupancy-stats')
def api_occupancy_stats():
    """获取出租率统计数据API"""
    months = request.args.get('months', 12, type=int)
    stats_data = get_occupancy_stats(months)
    return jsonify(stats_data)

def get_income_trend(days=30):
    """获取收入趋势数据"""
    end_date = date.today()
    start_date = end_date - timedelta(days=days-1)
    
    trend_data = []
    current_date = start_date
    
    while current_date <= end_date:
        daily_income = db.session.query(db.func.sum(RentPayment.amount)).filter(
            RentPayment.payment_date == current_date,
            RentPayment.status == 'paid'
        ).scalar() or 0
        
        trend_data.append({
            'date': current_date.strftime('%Y-%m-%d'),
            'income': float(daily_income)
        })
        
        current_date += timedelta(days=1)
    
    return trend_data

def get_expense_by_category(month_date):
    """获取指定月份的支出分类统计"""
    next_month = month_date.replace(day=28) + timedelta(days=4)
    next_month = next_month.replace(day=1)
    
    result = db.session.query(
        ExpenseCategory.name,
        ExpenseCategory.type,
        db.func.sum(Expense.amount).label('total')
    ).join(Expense).filter(
        Expense.expense_date >= month_date,
        Expense.expense_date < next_month,
        Expense.status == 'paid'
    ).group_by(ExpenseCategory.id).all()
    
    return [
        {
            'category': row.name,
            'type': row.type,
            'amount': float(row.total) if row.total else 0
        }
        for row in result
    ]

def get_expense_analysis(months=6):
    """获取支出分析数据"""
    end_date = date.today().replace(day=1)
    start_date = (end_date - timedelta(days=1)).replace(day=1)
    for _ in range(months-1):
        start_date = (start_date - timedelta(days=1)).replace(day=1)
    
    analysis = {
        'months': [],
        'public': [],
        'maintenance': [],
        'fixed': [],
        'other': []
    }
    
    current = start_date
    while current <= end_date:
        month_str = current.strftime('%Y-%m')
        next_month = current.replace(day=28) + timedelta(days=4)
        next_month = next_month.replace(day=1)
        
        # 查询各类支出
        for expense_type in ['public', 'maintenance', 'fixed', 'other']:
            total = db.session.query(db.func.sum(Expense.amount)).join(ExpenseCategory).filter(
                Expense.expense_date >= current,
                Expense.expense_date < next_month,
                Expense.status == 'paid',
                ExpenseCategory.type == expense_type
            ).scalar() or 0
            
            analysis[expense_type].append(float(total))
        
        analysis['months'].append(month_str)
        current = next_month
    
    return analysis

def get_occupancy_stats(months=12):
    """获取出租率统计数据"""
    end_date = date.today().replace(day=1)
    start_date = (end_date - timedelta(days=1)).replace(day=1)
    for _ in range(months-1):
        start_date = (start_date - timedelta(days=1)).replace(day=1)
    
    stats = {
        'months': [],
        'occupancy_rates': [],
        'rent_income': []
    }
    
    current = start_date
    while current <= end_date:
        month_str = current.strftime('%Y-%m')
        next_month = current.replace(day=28) + timedelta(days=4)
        next_month = next_month.replace(day=1)
        
        # 计算该月平均出租率（简化：使用月末数据）
        month_end = next_month - timedelta(days=1)
        
        total_rooms = Room.query.filter(
            Room.status == 'active',
            Room.created_at <= month_end
        ).count()
        
        occupied_rooms = db.session.query(db.func.count(db.distinct(Lease.room_id))).filter(
            Lease.status == 'active',
            Lease.start_date <= month_end,
            Lease.end_date >= month_end
        ).scalar() or 0
        
        occupancy_rate = round((occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0, 1)
        
        # 计算该月租金收入
        rent_income = db.session.query(db.func.sum(RentPayment.amount)).filter(
            RentPayment.payment_date >= current,
            RentPayment.payment_date < next_month,
            RentPayment.status == 'paid'
        ).scalar() or 0
        
        stats['months'].append(month_str)
        stats['occupancy_rates'].append(occupancy_rate)
        stats['rent_income'].append(float(rent_income))
        
        current = next_month
    
    return stats

def get_overdue_payments():
    """获取逾期未付租金"""
    today = date.today()
    
    # 查找所有活跃租约
    active_leases = Lease.query.filter_by(status='active').all()
    
    overdue_list = []
    for lease in active_leases:
        # 检查本月租金是否已支付
        current_month = today.replace(day=1)
        paid = RentPayment.query.filter(
            RentPayment.lease_id == lease.id,
            RentPayment.period_start == current_month,
            RentPayment.status == 'paid'
        ).first()
        
        if not paid and today.day > lease.payment_day + 3:  # 超过支付日3天
            overdue_days = today.day - lease.payment_day - 3
            late_fee = lease.rent_amount * lease.late_fee_rate * overdue_days
            
            overdue_list.append({
                'lease': lease,
                'tenant': lease.tenant,
                'room': lease.room,
                'amount': lease.rent_amount,
                'overdue_days': overdue_days,
                'late_fee': late_fee,
                'total_due': lease.rent_amount + late_fee
            })
    
    return overdue_list
'''

with open(os.path.join(landlord_dir, 'dashboard.py'), 'w') as f:
    f.write(dashboard_content)

# 创建tenants.py
tenants_content = '''"""
租客管理路由
"""

from flask import render_template, request, jsonify, redirect, url_for, flash
from datetime import datetime
from sqlalchemy import or_
from models import db, Tenant, Lease
from . import bp

@bp.route('/tenants')
def tenant_list():
    """租客列表"""
    search = request.args.get('search', '')
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    query = Tenant.query
    
    if search:
        query = query.filter(or_(
            Tenant.name.contains(search),
            Tenant.phone.contains(search),
            Tenant.id_number.contains(search)
        ))
    
    tenants = query.order_by(Tenant.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('landlord/tenants.html',
        tenants=tenants,
        search=search
    )

@bp.route('/tenants/<int:tenant_id>')
def tenant_detail(tenant_id):
    """租客详情"""
    tenant = Tenant.query.get_or_404(tenant_id)
    
    # 获取租客的租约历史
    leases = Lease.query.filter_by(tenant_id=tenant_id).order_by(
        Lease.start_date.desc()
    ).all()
    
    # 获取当前租约
    current_lease = None
    for lease in leases:
        if lease.status == 'active':
            current_lease = lease
            break
    
    # 获取支付记录
    from models import RentPayment
    payments = RentPayment.query.filter_by(tenant_id=tenant_id).order_by(
        RentPayment.payment_date.desc()
    ).limit(10).all()
    
    return render_template('landlord/tenant_detail.html',
        tenant=tenant,
        leases=leases,
        current_lease=current_lease,
        payments=payments
    )

@bp.route('/tenants/create', methods=['GET', 'POST'])
def tenant_create():
    """创建新租客"""
    if request.method == 'POST':
        try:
            tenant = Tenant(
                name=request.form['name'],
                phone=request.form['phone'],
                id_number=request.form.get('id_number', ''),
                wechat=request.form.get('wechat', ''),
                emergency_contact=request.form.get('emergency_contact', ''),
                emergency_phone=request.form.get('emergency_phone', ''),
                address=request.form.get('address', ''),
                work_unit=request.form.get('work_unit', ''),
                notes=request.form.get('notes', '')
            )
            
            db.session.add(tenant)
            db.session.commit()
            
            flash(f'租客 {tenant.name} 创建成功', 'success')
            return redirect(url_for('landlord.tenant_detail', tenant_id=tenant.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'创建租客失败: {str(e)}', 'danger')
    
    return render_template('landlord/tenant_form.html', tenant=None)

@bp.route('/tenants/<int:tenant_id>/edit', methods=['GET', 'POST'])
def tenant_edit(tenant_id):
    """编辑租客信息"""
    tenant = Tenant.query.get_or_404(tenant_id)
    
    if request.method == 'POST':
        try:
            tenant.name = request.form['name']
            tenant.phone = request.form['phone']
            tenant.id_number = request.form.get('id_number', '')
            tenant.wechat = request.form.get('wechat', '')
            tenant.emergency_contact = request.form.get('emergency_contact', '')
            tenant.emergency_phone = request.form.get('emergency_phone', '')
            tenant.address = request.form.get('address', '')
            tenant.work_unit = request.form.get('work_unit', '')
            tenant.notes = request.form.get('notes', '')
            tenant.updated_at = datetime.now()
            
            db.session.commit()
            flash(f'租客信息更新成功', 'success')
            return redirect(url_for('landlord.tenant_detail', tenant_id=tenant.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'更新租客信息失败: {str(e)}', 'danger')
    
    return render_template('landlord/tenant_form.html', tenant=tenant)

@bp.route('/tenants/<int:tenant_id>/delete', methods=['POST'])
def tenant_delete(tenant_id):
    """删除租客"""
    tenant = Tenant.query.get_or_404(tenant_id)
    
    # 检查是否有活跃租约
    active_leases = Lease.query.filter_by(
        tenant_id=tenant_id, status='active'
    ).count()
    
    if active_leases > 0:
        flash('无法删除有活跃租约的租客', 'danger')
        return redirect(url_for('landlord.tenant_detail', tenant_id=tenant_id))
    
    try:
        db.session.delete(tenant)
        db.session.commit()
        flash(f'租客 {tenant.name} 已删除', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'删除租客失败: {str(e)}', 'danger')
    
    return redirect(url_for('landlord.tenant_list'))

@bp.route('/api/tenants/search')
def api_tenant_search():
    """租客搜索API（用于自动完成）"""
    search = request.args.get('q', '')
    limit = request.args.get('limit', 10, type=int)
    
    if not search or len(search) < 2:
        return jsonify([])
    
    tenants = Tenant.query.filter(or_(
        Tenant.name.contains(search),
        Tenant.phone.contains(search)
    )).limit(limit).all()
    
    results = [
        {
            'id': t.id,
            'name': t.name,
            'phone': t.phone,
            'text': f'{t.name} ({t.phone})'
        }
        for t in tenants
    ]
    
    return jsonify(results)
'''

with open(os.path.join(landlord_dir, 'tenants.py'), 'w') as f:
    f.write(tenants_content)

# 创建leases.py
leases_content = '''"""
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
            lease.notes = f"{lease.notes}\\n\\n终止原因: {termination_reason}"
        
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
            lease.notes = f"{lease.notes}\\n\\n续租备注: {renewal_notes}"
        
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
'''

with open(os.path.join(landlord_dir, 'leases.py'), 'w') as f:
    f.write(leases_content)

print("✅ 房东管理路由模块创建完成")
print("📁 创建的文件:")
print(f"  - {landlord_dir}/__init__.py")
print(f"  - {landlord_dir}/dashboard.py")
print(f"  - {landlord_dir}/tenants.py")
print(f"  - {landlord_dir}/leases.py")
print("\n⚠️ 需要继续创建: payments.py, expenses.py, settlements.py 和对应的模板文件")