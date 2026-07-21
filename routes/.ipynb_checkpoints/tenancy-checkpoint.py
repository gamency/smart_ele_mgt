from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, DepositRecord
from datetime import datetime

bp = Blueprint('tenancy', __name__, url_prefix='/tenancy')


# ========== 页面路由 ==========
@bp.route('/')
def index():
    """租约列表"""
    status_filter = request.args.get('status', 'all')
    query = TenancyRecord.query
    
    if status_filter != 'all':
        query = query.filter(TenancyRecord.status == status_filter)
    
    tenancies = query.order_by(TenancyRecord.start_date.desc()).all()
    return render_template('tenancy/index.html', tenancies=tenancies, status_filter=status_filter)


@bp.route('/create')
def create():
    """新增租约页面"""
    rooms = Room.query.filter_by(status='active').all()
    return render_template('tenancy/create.html', rooms=rooms)


@bp.route('/store', methods=['POST'])
def store():
    """保存新增租约"""
    room_id = request.form.get('room_id', type=int)
    tenant_name = request.form.get('tenant_name')
    tenant_phone = request.form.get('tenant_phone')
    start_date_str = request.form.get('start_date')
    end_date_str = request.form.get('end_date')
    monthly_rent = request.form.get('monthly_rent', type=float)
    deposit_str = request.form.get('deposit')
    billing_mode = request.form.get('billing_mode', 'monthly')
    note = request.form.get('note')

    if not all([room_id, tenant_name, start_date_str, monthly_rent]):
        flash('请填写完整信息', 'danger')
        return redirect(url_for('tenancy.create'))

    start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
    
    if end_date_str and end_date_str.strip():
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    else:
        end_date = None
    
    if deposit_str and deposit_str.strip():
        deposit = float(deposit_str)
    else:
        deposit = None

    tenancy = TenancyRecord(
        room_id=room_id,
        tenant_name=tenant_name,
        tenant_phone=tenant_phone,
        start_date=start_date,
        end_date=end_date,
        monthly_rent=monthly_rent,
        deposit=deposit,
        billing_mode=billing_mode,
        note=note,
        status='active'
    )
    db.session.add(tenancy)
    db.session.commit()

    flash(f'租约已创建：{tenant_name} - {tenancy.room.name}', 'success')
    return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))


@bp.route('/<int:tenancy_id>')
def detail(tenancy_id):
    """租约详情"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    return render_template('tenancy/detail.html', tenancy=tenancy)


@bp.route('/<int:tenancy_id>/edit')
def edit(tenancy_id):
    """编辑租约页面"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    rooms = Room.query.filter_by(status='active').all()
    return render_template('tenancy/edit.html', tenancy=tenancy, rooms=rooms)


@bp.route('/<int:tenancy_id>/update', methods=['POST'])
def update(tenancy_id):
    """更新租约"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    
    tenancy.tenant_name = request.form.get('tenant_name')
    tenancy.tenant_phone = request.form.get('tenant_phone')
    
    start_date_str = request.form.get('start_date')
    if start_date_str:
        tenancy.start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
    
    end_date_str = request.form.get('end_date')
    if end_date_str and end_date_str.strip():
        tenancy.end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    else:
        tenancy.end_date = None
    
    monthly_rent = request.form.get('monthly_rent', type=float)
    if monthly_rent is not None:
        tenancy.monthly_rent = monthly_rent
    
    deposit_str = request.form.get('deposit')
    if deposit_str and deposit_str.strip():
        tenancy.deposit = float(deposit_str)
    else:
        tenancy.deposit = None
    
    tenancy.billing_mode = request.form.get('billing_mode', 'monthly')
    tenancy.note = request.form.get('note')
    tenancy.updated_at = datetime.now()

    db.session.commit()
    flash('租约已更新', 'success')
    return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))


@bp.route('/<int:tenancy_id>/end', methods=['GET', 'POST'])
def end(tenancy_id):
    """终止租约"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    
    if request.method == 'POST':
        end_date_str = request.form.get('end_date')
        if end_date_str:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            tenancy.end_date = end_date
            tenancy.status = 'ended'
            tenancy.updated_at = datetime.now()
            db.session.commit()
            flash('租约已终止', 'success')
            return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))
        else:
            flash('请选择终止日期', 'danger')
            return render_template('tenancy/end.html', tenancy=tenancy, today=datetime.now().date())
    
    return render_template('tenancy/end.html', tenancy=tenancy, today=datetime.now().date())