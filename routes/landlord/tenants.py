"""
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
