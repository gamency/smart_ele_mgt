# routes/tenancy.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, DepositRecord
from datetime import datetime, timedelta
from sqlalchemy import func, or_

bp = Blueprint('tenancy', __name__, url_prefix='/tenancy')


# ========== 辅助函数：获取租约状态标签 ==========
def get_tenancy_status(tenancy):
    """获取租约状态标签和颜色"""
    today = datetime.now().date()
    if tenancy.status == 'ended':
        return '已结束', 'secondary'
    if tenancy.status == 'pending':
        return '待生效', 'warning'
    # active 状态
    if tenancy.end_date:
        days_left = (tenancy.end_date - today).days
        if days_left < 0:
            return '逾期', 'danger'
        elif days_left <= 7:
            return f'即将到期 ({days_left}天)', 'orange'
        elif days_left > 180:
            return '长租 ✅', 'success'
        else:
            return '短租', 'primary'
    else:
        return '进行中', 'success'


# ========== 概览页面 ==========
@bp.route('/')
def index():
    today = datetime.now().date()
    status_filter = request.args.get('status', 'all')
    view_mode = request.args.get('view', 'card')

    # ===== 1. 获取所有活跃房间（排除公共用电） =====
    all_rooms = Room.query.filter(
        Room.status == 'active',
        Room.room_type != '公共用电'
    ).order_by(Room.floor, Room.sort_order).all()
    total_rooms = len(all_rooms)

    # 公共用电房间数
    public_rooms = Room.query.filter(
        Room.status == 'active',
        Room.room_type == '公共用电'
    ).count()

    # ===== 2. 获取所有租约 =====
    all_tenancies = TenancyRecord.query.all()
    active_tenancies = [t for t in all_tenancies if t.status == 'active']
    
    # 已出租房间ID列表
    rented_room_ids = [t.room_id for t in active_tenancies]
    rented_count = len(rented_room_ids)

    # ===== 3. 构建房间状态映射（统一数据源） =====
    room_status_map = {}
    for room in all_rooms:
        if room.room_type in ['房东自住', '商铺自营']:
            room_status_map[room.id] = 'self_use'
        elif room.id in rented_room_ids:
            tenancy = next((t for t in active_tenancies if t.room_id == room.id), None)
            if tenancy and tenancy.end_date:
                days = (tenancy.end_date - today).days
                if days > 180:
                    room_status_map[room.id] = 'long_term'
                elif days < 0:
                    room_status_map[room.id] = 'overdue'
                elif days <= 7:
                    room_status_map[room.id] = 'expiring'
                else:
                    room_status_map[room.id] = 'short_term'
            else:
                room_status_map[room.id] = 'long_term'
        else:
            room_status_map[room.id] = 'vacant'
    
    # ===== 4. 统计数量（所有数据来自同一数据源） =====
    self_use_count = sum(1 for s in room_status_map.values() if s == 'self_use')
    vacant_count = sum(1 for s in room_status_map.values() if s == 'vacant')
    
    # 出租率
    rentable_rooms = total_rooms - self_use_count
    occupancy_rate = round(rented_count / rentable_rooms * 100, 1) if rentable_rooms > 0 else 0
    
    # 月租金总和
    total_monthly_rent = sum(t.monthly_rent for t in active_tenancies)

    # 即将到期（7天内）
    expiring_soon = [t for t in active_tenancies if t.end_date and 0 <= (t.end_date - today).days <= 7]
    overdue = [t for t in active_tenancies if t.end_date and (t.end_date - today).days < 0]

    # ===== 5. 租约列表（显示所有房间） =====
    # 构建所有房间的租约信息（包括空置和自用）
    room_tenancy_list = []
    for room in all_rooms:
        tenancy = next((t for t in all_tenancies if t.room_id == room.id), None)
        status = room_status_map.get(room.id, 'vacant')
        
        # 应用筛选
        if status_filter == 'active' and not (tenancy and tenancy.status == 'active'):
            continue
        elif status_filter == 'ended' and not (tenancy and tenancy.status == 'ended'):
            continue
        elif status_filter == 'pending' and not (tenancy and tenancy.status == 'pending'):
            continue
        elif status_filter == 'expiring' and status != 'expiring':
            continue
        elif status_filter == 'overdue' and status != 'overdue':
            continue
        
        room_tenancy_list.append({
            'room': room,
            'tenancy': tenancy,
            'status': status
        })
    
    # ===== 6. 按楼层分组 =====
    floors = {}
    for item in room_tenancy_list:
        floor = item['room'].floor
        if floor not in floors:
            floors[floor] = []
        floors[floor].append(item)
    # sorted_floors = sorted(floors.items(), key=lambda x: x[0])
    sorted_floors = sorted(floors.items(), key=lambda x: x[0] if x[0] != 999 else 9999)

    # ===== 历史租客统计 =====
    # 统计该房间曾经有过多少租客（去重）
    all_tenancy_rooms = db.session.query(TenancyRecord.room_id).distinct().all()
    total_tenants_history = TenancyRecord.query.filter(TenancyRecord.status == 'ended').count()
    
    # 统计每个房间的历史租客数（用于列表显示）
    room_tenant_history = {}
    for room in all_rooms:
        count = TenancyRecord.query.filter_by(room_id=room.id).count()
        room_tenant_history[room.id] = count

    return render_template('tenancy/index.html',
                         total_rooms=total_rooms,
                         rented_count=rented_count,
                         vacant_count=vacant_count,
                         self_use_count=self_use_count,
                         public_rooms=public_rooms,
                         occupancy_rate=occupancy_rate,
                         total_monthly_rent=round(total_monthly_rent, 2),
                         expiring_soon_count=len(expiring_soon),
                         overdue_count=len(overdue),
                         room_tenancy_list=room_tenancy_list,
                         status_filter=status_filter,
                         view_mode=view_mode,
                         sorted_floors=sorted_floors,
                         total_tenants_history=total_tenants_history,
                         now=datetime.now())


# ========== 创建租约页面 ==========
@bp.route('/create')
def create():
    rooms = Room.query.filter_by(status='active').all()
    # 预选房间
    preselected_room_id = request.args.get('room_id', type=int)
    return render_template('tenancy/create.html', rooms=rooms, preselected_room_id=preselected_room_id)


# ========== 保存新增租约（联动） ==========
@bp.route('/store', methods=['POST'])
def store():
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

    room = Room.query.get(room_id)
    if not room:
        flash('房间不存在', 'danger')
        return redirect(url_for('tenancy.create'))

    # 检查房间是否已被占用
    existing = TenancyRecord.query.filter(
        TenancyRecord.room_id == room_id,
        TenancyRecord.status == 'active'
    ).first()
    if existing:
        flash(f'房间 {room.name} 已有活跃租约，请先结束旧租约', 'danger')
        return redirect(url_for('tenancy.create'))

    start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
    end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str and end_date_str.strip() else None
    deposit = float(deposit_str) if deposit_str and deposit_str.strip() else None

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

    # ===== 联动1：更新房间类型 =====
    if room.room_type in ['商铺', '商铺自营']:
        room.room_type = '商铺出租'
    else:
        room.room_type = '分户出租'
    
    # ===== 联动2：更新费用承担方（如果存在 cost_owner 字段） =====
    if hasattr(room, 'cost_owner'):
        room.cost_owner = 'tenant'

    db.session.commit()
    flash(f'租约已创建：{tenant_name} - {room.name}（房间状态已更新为 {room.room_type}，费用由租客承担）', 'success')
    return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))


# ========== 租约详情 ==========
@bp.route('/<int:tenancy_id>')
def detail(tenancy_id):
    """租约详情 - 包含历史租约"""
    current_tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    room = current_tenancy.room
    
    # 获取该房间的所有租约（按时间倒序）
    all_tenancies = TenancyRecord.query.filter_by(room_id=room.id).order_by(
        TenancyRecord.start_date.desc()
    ).all()
    
    # 为每个租约补充账单统计
    for t in all_tenancies:
        bills = RentBill.query.filter_by(tenancy_id=t.id).all()
        t.bill_count = len(bills)
        t.total_receivable = sum(b.total_amount for b in bills)
        t.total_paid = sum(p.amount for p in PaymentRecord.query.filter_by(tenancy_id=t.id).all())
        t.balance = t.total_receivable - t.total_paid
        
        # 判断账单是否全部结清
        unpaid_bills = [b for b in bills if b.status in ['pending', 'partial']]
        t.all_settled = len(unpaid_bills) == 0
    
    return render_template('tenancy/detail.html',
                         tenancy=current_tenancy,
                         room=room,
                         all_tenancies=all_tenancies,
                         now=datetime.now())


# ========== 编辑租约页面 ==========
@bp.route('/<int:tenancy_id>/edit')
def edit(tenancy_id):
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    rooms = Room.query.filter_by(status='active').all()
    return render_template('tenancy/edit.html', tenancy=tenancy, rooms=rooms)


# ========== 更新租约 ==========
@bp.route('/<int:tenancy_id>/update', methods=['POST'])
def update(tenancy_id):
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


# ========== 终止租约（联动） ==========
@bp.route('/<int:tenancy_id>/end', methods=['GET', 'POST'])
def end(tenancy_id):
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    room = Room.query.get(tenancy.room_id)

    if request.method == 'POST':
        end_date_str = request.form.get('end_date')
        if end_date_str:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            tenancy.end_date = end_date
            tenancy.status = 'ended'
            tenancy.updated_at = datetime.now()

            # ===== 联动1：更新房间类型为空置 =====
            if room.room_type in ['分户出租', '商铺出租']:
                room.room_type = '空置'
            
            # ===== 联动2：更新费用承担方 =====
            if hasattr(room, 'cost_owner'):
                room.cost_owner = 'landlord'

            db.session.commit()
            flash(f'租约已终止，房间 {room.name} 已恢复为 {room.room_type}，费用恢复由房东承担', 'success')
            return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))
        else:
            flash('请选择终止日期', 'danger')
            return render_template('tenancy/end.html', tenancy=tenancy, today=datetime.now().date())

    return render_template('tenancy/end.html', tenancy=tenancy, today=datetime.now().date())


# ========== 删除租约 ==========
@bp.route('/<int:tenancy_id>/delete', methods=['POST'])
def delete(tenancy_id):
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    db.session.delete(tenancy)
    db.session.commit()
    flash('租约已删除', 'success')
    return redirect(url_for('tenancy.index'))

# ========== 其他原有功能（如果有） ==========
# 可根据需要补充付款记录、账单等关联功能

@bp.app_context_processor
def inject_tenancy_status():
    return {
        'get_tenancy_status': get_tenancy_status
    }