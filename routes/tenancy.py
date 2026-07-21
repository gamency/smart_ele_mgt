# routes/tenancy.py
from flask import Blueprint, request, jsonify, render_template, flash, redirect, url_for
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, DepositRecord
from datetime import datetime, timedelta
from sqlalchemy import func

bp = Blueprint('tenancy', __name__, url_prefix='/tenancy')

# ========== 页面路由 ==========

@bp.route('/')
def index():
    """租约管理首页"""
    tenancies = TenancyRecord.query.order_by(TenancyRecord.start_date.desc()).all()
    rooms = Room.query.filter_by(status='active').all()
    return render_template('tenancy/index.html', tenancies=tenancies, rooms=rooms)

@bp.route('/create', methods=['GET', 'POST'])
def create():
    """创建租约"""
    rooms = Room.query.filter_by(status='active').all()
    
    if request.method == 'POST':
        room_id = request.form.get('room_id')
        tenant_name = request.form.get('tenant_name')
        tenant_phone = request.form.get('tenant_phone')
        start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        end_date = request.form.get('end_date')
        if end_date:
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        monthly_rent = float(request.form.get('monthly_rent'))
        deposit = float(request.form.get('deposit', 0))
        billing_mode = request.form.get('billing_mode', 'monthly')
        note = request.form.get('note', '')
        
        tenancy = TenancyRecord(
            room_id=room_id,
            tenant_name=tenant_name,
            tenant_phone=tenant_phone,
            start_date=start_date,
            end_date=end_date,
            monthly_rent=monthly_rent,
            deposit=deposit,
            billing_mode=billing_mode,
            status='active',
            note=note
        )
        db.session.add(tenancy)
        db.session.commit()
        
        # 如果收押金，记录押金
        if deposit > 0:
            deposit_record = DepositRecord(
                room_id=room_id,
                tenancy_id=tenancy.id,
                amount=deposit,
                received_date=datetime.now().date(),
                status='active'
            )
            db.session.add(deposit_record)
            db.session.commit()
        
        flash('租约创建成功！', 'success')
        return redirect(url_for('tenancy.index'))
    
    return render_template('tenancy/create.html', rooms=rooms)

@bp.route('/<int:tenancy_id>')
def detail(tenancy_id):
    """租约详情"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    bills = RentBill.query.filter_by(tenancy_id=tenancy_id).order_by(RentBill.bill_month.desc()).all()
    payments = PaymentRecord.query.filter_by(tenancy_id=tenancy_id).order_by(PaymentRecord.payment_date.desc()).all()
    deposits = DepositRecord.query.filter_by(tenancy_id=tenancy_id).all()
    return render_template('tenancy/detail.html', 
                         tenancy=tenancy, 
                         bills=bills, 
                         payments=payments,
                         deposits=deposits)

@bp.route('/<int:tenancy_id>/edit', methods=['GET', 'POST'])
def edit(tenancy_id):
    """编辑租约"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    rooms = Room.query.filter_by(status='active').all()
    
    if request.method == 'POST':
        tenancy.tenant_name = request.form.get('tenant_name')
        tenancy.tenant_phone = request.form.get('tenant_phone')
        tenancy.start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        end_date = request.form.get('end_date')
        tenancy.end_date = datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else None
        tenancy.monthly_rent = float(request.form.get('monthly_rent'))
        tenancy.deposit = float(request.form.get('deposit', 0))
        tenancy.billing_mode = request.form.get('billing_mode', 'monthly')
        tenancy.note = request.form.get('note', '')
        tenancy.updated_at = datetime.now()
        
        db.session.commit()
        flash('租约已更新', 'success')
        return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))
    
    return render_template('tenancy/edit.html', tenancy=tenancy, rooms=rooms)

@bp.route('/<int:tenancy_id>/terminate', methods=['POST'])
def terminate(tenancy_id):
    """终止租约"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    if tenancy.status != 'active':
        flash('租约已终止', 'warning')
        return redirect(url_for('tenancy.index'))
    
    # 计算最后结算
    tenancy.end_date = datetime.now().date()
    tenancy.status = 'ended'
    tenancy.updated_at = datetime.now()
    db.session.commit()
    
    flash('租约已终止，请核对水电费及押金结算', 'success')
    return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))

@bp.route('/<int:tenancy_id>/generate_bills', methods=['POST'])
def generate_bills(tenancy_id):
    """手动生成该租约的应收账单（补录历史月份）"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    # 生成从租约开始到当前月的所有月份账单
    start_month = tenancy.start_date.replace(day=1)
    end_month = datetime.now().date().replace(day=1)
    
    current = start_month
    count = 0
    while current <= end_month:
        # 检查是否已存在
        existing = RentBill.query.filter_by(
            tenancy_id=tenancy_id,
            bill_month=current.strftime('%Y-%m')
        ).first()
        if not existing:
            bill = RentBill(
                room_id=tenancy.room_id,
                tenancy_id=tenancy.id,
                bill_month=current.strftime('%Y-%m'),
                period_start=current,
                period_end=(current + timedelta(days=32)).replace(day=1) - timedelta(days=1),
                rent_amount=tenancy.monthly_rent,
                total_amount=tenancy.monthly_rent,
                status='pending',
                generated_at=datetime.now()
            )
            db.session.add(bill)
            count += 1
        current = (current + timedelta(days=32)).replace(day=1)
    
    db.session.commit()
    flash(f'已生成 {count} 个月份的账单', 'success')
    return redirect(url_for('tenancy.detail', tenancy_id=tenancy_id))

# ========== API 接口 ==========

@bp.route('/api/list', methods=['GET'])
def api_list():
    """获取租约列表"""
    tenancies = TenancyRecord.query.all()
    return jsonify([{
        'id': t.id,
        'room_id': t.room_id,
        'room_name': t.room.name if t.room else '',
        'tenant_name': t.tenant_name,
        'tenant_phone': t.tenant_phone,
        'start_date': t.start_date.isoformat(),
        'end_date': t.end_date.isoformat() if t.end_date else None,
        'monthly_rent': t.monthly_rent,
        'deposit': t.deposit,
        'status': t.status,
        'billing_mode': t.billing_mode
    } for t in tenancies])

@bp.route('/api/<int:tenancy_id>', methods=['GET'])
def api_detail(tenancy_id):
    """获取租约详情"""
    t = TenancyRecord.query.get_or_404(tenancy_id)
    return jsonify({
        'id': t.id,
        'room_id': t.room_id,
        'room_name': t.room.name if t.room else '',
        'tenant_name': t.tenant_name,
        'tenant_phone': t.tenant_phone,
        'start_date': t.start_date.isoformat(),
        'end_date': t.end_date.isoformat() if t.end_date else None,
        'monthly_rent': t.monthly_rent,
        'deposit': t.deposit,
        'status': t.status,
        'billing_mode': t.billing_mode,
        'note': t.note,
        'created_at': t.created_at.isoformat()
    })

@bp.route('/api/<int:tenancy_id>/payments', methods=['GET'])
def api_payments(tenancy_id):
    """获取租约的付款记录"""
    payments = PaymentRecord.query.filter_by(tenancy_id=tenancy_id).order_by(PaymentRecord.payment_date.desc()).all()
    return jsonify([{
        'id': p.id,
        'amount': p.amount,
        'payment_date': p.payment_date.isoformat() if p.payment_date else None,
        'payment_method': p.payment_method,
        'note': p.note,
        'bill_id': p.bill_id
    } for p in payments])