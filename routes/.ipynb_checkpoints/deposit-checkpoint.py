# routes/deposit.py
from flask import Blueprint, render_template, request, jsonify
from models import db, Room, TenancyRecord, DepositRecord, PaymentRecord
from datetime import datetime
from sqlalchemy import func, and_

bp = Blueprint('deposit', __name__, url_prefix='/deposit')


@bp.route('/')
def index():
    """押金管理页面"""
    # 获取所有押金记录（关联租约和房间）
    deposits = DepositRecord.query.join(
        TenancyRecord, DepositRecord.tenancy_id == TenancyRecord.id
    ).join(
        Room, DepositRecord.room_id == Room.id
    ).order_by(DepositRecord.created_at.desc()).all()
    
    # 统计卡片
    total_deposit = 0
    total_active = 0
    total_refunded = 0
    total_partial = 0
    
    for d in deposits:
        total_deposit += d.amount
        if d.status == 'active':
            total_active += d.amount
        elif d.status == 'refunded':
            total_refunded += d.amount
        elif d.status == 'partial_refund':
            total_partial += d.amount
    
    return render_template('deposit/index.html',
                         deposits=deposits,
                         total_deposit=round(total_deposit, 2),
                         total_active=round(total_active, 2),
                         total_refunded=round(total_refunded, 2),
                         total_partial=round(total_partial, 2),
                         count=len(deposits),
                         now=datetime.now())


@bp.route('/api/<int:deposit_id>')
def api_detail(deposit_id):
    """获取押金详情（用于弹窗）"""
    deposit = DepositRecord.query.get_or_404(deposit_id)
    tenancy = deposit.tenancy
    room = deposit.room
    
    return jsonify({
        'id': deposit.id,
        'room_name': room.name,
        'tenant_name': tenancy.tenant_name,
        'amount': deposit.amount,
        'received_date': deposit.received_date.strftime('%Y-%m-%d'),
        'refund_date': deposit.refund_date.strftime('%Y-%m-%d') if deposit.refund_date else None,
        'refund_amount': deposit.refund_amount,
        'deduction_note': deposit.deduction_note,
        'status': deposit.status,
        'status_label': {
            'active': '持有中',
            'refunded': '已退还',
            'partial_refund': '部分退还'
        }.get(deposit.status, deposit.status),
        'status_color': {
            'active': 'success',
            'refunded': 'primary',
            'partial_refund': 'warning'
        }.get(deposit.status, 'secondary'),
        'tenancy_id': tenancy.id,
        'start_date': tenancy.start_date.strftime('%Y-%m-%d'),
        'end_date': tenancy.end_date.strftime('%Y-%m-%d') if tenancy.end_date else None
    })