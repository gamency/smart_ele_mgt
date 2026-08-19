# routes/tenancy.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from models import db, Room, TenancyRecord, RentBill, PaymentRecord, DepositRecord, MeterReading
from datetime import datetime, timedelta
from sqlalchemy import func, or_
from utils.wiki_sync import sync_tenancy_page, sync_room_page, sync_index_page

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

    # ===== 3. 构建房间状态映射 =====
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
    
    # ===== 押金统计 =====
    deposits = DepositRecord.query.all()
    total_deposit = sum(d.amount for d in deposits)
    active_deposits = [d for d in deposits if d.status == 'active']
    active_deposit_count = len(active_deposits)
    
    # ===== 4. 统计数量 =====
    self_use_count = sum(1 for s in room_status_map.values() if s == 'self_use')
    vacant_count = sum(1 for s in room_status_map.values() if s == 'vacant')
    
    rentable_rooms = total_rooms - self_use_count
    occupancy_rate = round(rented_count / rentable_rooms * 100, 1) if rentable_rooms > 0 else 0
    
    total_monthly_rent = sum(t.monthly_rent for t in active_tenancies)
    expiring_soon = [t for t in active_tenancies if t.end_date and 0 <= (t.end_date - today).days <= 7]
    overdue = [t for t in active_tenancies if t.end_date and (t.end_date - today).days < 0]

    # ===== 5. 租约列表 =====
    room_tenancy_list = []
    for room in all_rooms:
        tenancy = next((t for t in all_tenancies if t.room_id == room.id), None)
        status = room_status_map.get(room.id, 'vacant')
        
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
    sorted_floors = sorted(floors.items(), key=lambda x: x[0] if x[0] != 999 else 9999)

    # ===== 历史租客统计 =====
    total_tenants_history = TenancyRecord.query.filter(TenancyRecord.status == 'ended').count()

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
                         total_deposit=round(total_deposit, 2),
                         active_deposit_count=active_deposit_count,
                         now=datetime.now())


# ========== 创建租约页面 ==========
@bp.route('/create')
def create():
    rooms = Room.query.filter_by(status='active').all()
    preselected_room_id = request.args.get('room_id', type=int)
    return render_template('tenancy/create.html', rooms=rooms, preselected_room_id=preselected_room_id)


# ========== 保存新增租约（联动 + 押金+首月租金） ==========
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
    
    # 交租日
    collection_day_str = request.form.get('collection_day')
    if collection_day_str and collection_day_str.isdigit():
        collection_day = int(collection_day_str)
    else:
        collection_day = datetime.strptime(start_date_str, '%Y-%m-%d').day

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

    # ===== 获取起始抄表读数 =====
    initial_electric = request.form.get('initial_electric', type=float) or 0
    initial_cold_water = request.form.get('initial_cold_water', type=float) or 0
    initial_hot_water = request.form.get('initial_hot_water', type=float) or 0

    # ===== 创建租约 =====
    tenancy = TenancyRecord(
        room_id=room_id,
        tenant_name=tenant_name,
        tenant_phone=tenant_phone,
        start_date=start_date,
        end_date=end_date,
        monthly_rent=monthly_rent,
        deposit=deposit,
        billing_mode=billing_mode,
        collection_day=collection_day,
        deposit_held=deposit or 0,
        note=note,
        status='active',
        initial_electric=initial_electric,
        initial_cold_water=initial_cold_water,
        initial_hot_water=initial_hot_water
    )
    db.session.add(tenancy)
    db.session.flush()

    # ===== 联动1：更新房间类型 =====
    if room.room_type in ['商铺', '商铺自营']:
        room.room_type = '商铺出租'
    else:
        room.room_type = '分户出租'
    
    # ===== 联动2：更新费用承担方 =====
    if hasattr(room, 'cost_owner'):
        room.cost_owner = 'tenant'

    # ===== 新增：记录起始抄表到 meter_readings =====
    if initial_electric > 0:
        reading = MeterReading(
            room_id=room_id,
            reading_date=start_date,
            reading_value=initial_electric,
            resource_type='electric',
            source='manual',
            confirmed=True,
            point_id=1
        )
        db.session.add(reading)
    
    if initial_cold_water > 0:
        reading = MeterReading(
            room_id=room_id,
            reading_date=start_date,
            reading_value=initial_cold_water,
            resource_type='cold_water',
            source='manual',
            confirmed=True,
            point_id=1
        )
        db.session.add(reading)
    
    if initial_hot_water > 0:
        reading = MeterReading(
            room_id=room_id,
            reading_date=start_date,
            reading_value=initial_hot_water,
            resource_type='hot_water',
            source='manual',
            confirmed=True,
            point_id=1
        )
        db.session.add(reading)

    # ===== 记录押金 =====
    if deposit and deposit > 0:
        deposit_record = DepositRecord(
            room_id=room_id,
            tenancy_id=tenancy.id,
            amount=deposit,
            received_date=start_date,
            status='active',
            note='押金'
        )
        db.session.add(deposit_record)

    # ===== 首月租金 + 押金实收记录 =====
    payment_note = f"首月租金 ¥{monthly_rent}"
    if deposit:
        payment_note += f" + 押金 ¥{deposit}"
    payment = PaymentRecord(
        room_id=room_id,
        tenancy_id=tenancy.id,
        amount=monthly_rent + (deposit or 0),
        payment_date=start_date,
        payment_method='cash',
        note=payment_note
    )
    db.session.add(payment)

    # ===== 生成首月账单 =====
    try:
        from utils.billing import generate_initial_bill
        generate_initial_bill(tenancy, start_date)
    except Exception as e:
        flash(f'⚠️ 首月账单生成失败（可稍后手动生成）: {str(e)}', 'warning')

    db.session.commit()

    # ===== Wiki 同步 =====
    try:
        sync_tenancy_page(tenancy.id)
        sync_room_page(room_id)
        sync_index_page()
    except Exception as e:
        # Wiki 同步失败不影响主流程
        print(f"Wiki sync error: {e}")

    flash(f'租约已创建：{tenant_name} - {room.name}（起始抄表已记录，知识库已同步）', 'success')
    return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))


# ========== 租约详情 ==========
@bp.route('/<int:tenancy_id>')
def detail(tenancy_id):
    current_tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    room = current_tenancy.room
    
    all_tenancies = TenancyRecord.query.filter_by(room_id=room.id).order_by(
        TenancyRecord.start_date.desc()
    ).all()
    
    for t in all_tenancies:
        bills = RentBill.query.filter_by(tenancy_id=t.id).all()
        t.bill_count = len(bills)
        t.total_receivable = sum(b.total_amount for b in bills)
        t.total_paid = sum(p.amount for p in PaymentRecord.query.filter_by(tenancy_id=t.id).all())
        t.balance = t.total_receivable - t.total_paid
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


# ========== 终止租约（联动 + 押金退还/扣除） ==========
@bp.route('/<int:tenancy_id>/end', methods=['GET', 'POST'])
def end(tenancy_id):
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    room = Room.query.get(tenancy.room_id)

    if request.method == 'POST':
        end_date_str = request.form.get('end_date')
        if not end_date_str:
            flash('请选择终止日期', 'danger')
            return render_template('tenancy/end.html', tenancy=tenancy, today=datetime.now().date())

        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        tenancy.end_date = end_date
        tenancy.status = 'ended'
        tenancy.updated_at = datetime.now()

        # ===== 保存终止抄表读数 =====
        final_electric = request.form.get('final_electric', type=float)
        final_cold_water = request.form.get('final_cold_water', type=float)
        final_hot_water = request.form.get('final_hot_water', type=float)
        
        if final_electric is not None and final_electric > 0:
            tenancy.final_electric = final_electric
        if final_cold_water is not None and final_cold_water > 0:
            tenancy.final_cold_water = final_cold_water
        if final_hot_water is not None and final_hot_water > 0:
            tenancy.final_hot_water = final_hot_water

        # ===== 记录终止抄表到 meter_readings =====
        if final_electric and final_electric > 0:
            reading = MeterReading(
                room_id=room.id,
                reading_date=end_date,
                reading_value=final_electric,
                resource_type='electric',
                source='manual',
                confirmed=True,
                point_id=1
            )
            db.session.add(reading)
        
        if final_cold_water and final_cold_water > 0:
            reading = MeterReading(
                room_id=room.id,
                reading_date=end_date,
                reading_value=final_cold_water,
                resource_type='cold_water',
                source='manual',
                confirmed=True,
                point_id=1
            )
            db.session.add(reading)
        
        if final_hot_water and final_hot_water > 0:
            reading = MeterReading(
                room_id=room.id,
                reading_date=end_date,
                reading_value=final_hot_water,
                resource_type='hot_water',
                source='manual',
                confirmed=True,
                point_id=1
            )
            db.session.add(reading)

        # ===== 联动1：更新房间类型 =====
        if room.room_type in ['分户出租', '商铺出租']:
            room.room_type = '空置'
        
        # ===== 联动2：更新费用承担方 =====
        if hasattr(room, 'cost_owner'):
            room.cost_owner = 'landlord'

        # ===== 押金处理 =====
        deposit_held = tenancy.deposit or 0
        refund_amount = deposit_held
        
        # 1. 计算未付账单（欠费）
        unpaid_bills = RentBill.query.filter(
            RentBill.tenancy_id == tenancy.id,
            RentBill.status.in_(['pending', 'partial'])
        ).all()
        
        total_unpaid = 0
        for bill in unpaid_bills:
            paid = sum(p.amount for p in PaymentRecord.query.filter_by(bill_id=bill.id).all())
            total_unpaid += (bill.total_amount - paid)
        total_unpaid = max(0, total_unpaid)
        refund_amount -= total_unpaid

        # 2. 扣除维修费/清洁费等
        deduction_amount = float(request.form.get('deduction_amount', 0) or 0)
        deduction_note = request.form.get('deduction_note', '')
        refund_amount -= deduction_amount

        # 3. 最终应退押金（不能为负）
        refund_amount = max(0, refund_amount)

        # 4. 更新押金记录
        deposit_record = DepositRecord.query.filter_by(
            tenancy_id=tenancy.id,
            status='active'
        ).first()
        if deposit_record:
            deduction_parts = []
            if total_unpaid > 0:
                deduction_parts.append(f"欠费 ¥{total_unpaid:.2f}")
            if deduction_amount > 0:
                deduction_parts.append(f"扣除 ¥{deduction_amount:.2f}({deduction_note or '维修/清洁'})")
            deposit_record.status = 'refunded'
            deposit_record.refund_date = end_date
            deposit_record.refund_amount = refund_amount
            deposit_record.deduction_note = "；".join(deduction_parts) if deduction_parts else "全额退还"
        elif refund_amount > 0:
            deposit_record = DepositRecord(
                room_id=room.id,
                tenancy_id=tenancy.id,
                amount=deposit_held,
                received_date=tenancy.start_date,
                refund_date=end_date,
                refund_amount=refund_amount,
                status='refunded',
                deduction_note=f"退还 ¥{refund_amount:.2f}"
            )
            db.session.add(deposit_record)

        # 5. 记录退款
        if refund_amount > 0:
            refund_payment = PaymentRecord(
                room_id=room.id,
                tenancy_id=tenancy.id,
                amount=-refund_amount,
                payment_date=end_date,
                payment_method='refund',
                note=f"押金退还（扣除欠费 ¥{total_unpaid:.2f}{'、扣除 ' + deduction_note if deduction_amount > 0 else ''}）"
            )
            db.session.add(refund_payment)

        db.session.commit()

        # ===== Wiki 同步 =====
        try:
            sync_tenancy_page(tenancy.id)
            sync_room_page(room.id)
            sync_index_page()
        except Exception as e:
            print(f"Wiki sync error: {e}")

        flash_msg = f'租约已终止，房间 {room.name} 已恢复为 {room.room_type}'
        if refund_amount > 0:
            flash_msg += f'，押金已退 ¥{refund_amount:.2f}'
        elif deposit_held > 0 and refund_amount == 0:
            flash_msg += f'，押金已全部扣除（欠费 ¥{total_unpaid:.2f}）'
        flash(flash_msg, 'success')
        return redirect(url_for('tenancy.detail', tenancy_id=tenancy.id))

    return render_template('tenancy/end.html', tenancy=tenancy, today=datetime.now().date())


# ========== 删除租约（级联删除） ==========
@bp.route('/<int:tenancy_id>/delete', methods=['POST'])
def delete(tenancy_id):
    """删除租约（级联删除），用于测试数据清理或错误租约删除"""
    tenancy = TenancyRecord.query.get_or_404(tenancy_id)
    room = Room.query.get(tenancy.room_id)
    
    # 检查是否有已收款项
    payments = PaymentRecord.query.filter_by(tenancy_id=tenancy_id).all()
    paid_amount = sum(p.amount for p in payments if p.amount > 0)
    
    if paid_amount > 0:
        flash(f'⚠️ 该租约已有已收款项 ¥{paid_amount:.2f}，删除后账务数据将不完整', 'warning')
    
    # 1. 删除押金记录
    deposit_records = DepositRecord.query.filter_by(tenancy_id=tenancy_id).all()
    for dr in deposit_records:
        db.session.delete(dr)
    
    # 2. 删除付款记录
    payment_records = PaymentRecord.query.filter_by(tenancy_id=tenancy_id).all()
    for p in payment_records:
        db.session.delete(p)
    
    # 3. 删除账单
    bills = RentBill.query.filter_by(tenancy_id=tenancy_id).all()
    for b in bills:
        db.session.delete(b)
    
    # 4. 恢复房间类型
    if room:
        if room.room_type in ['分户出租', '商铺出租']:
            room.room_type = '空置'
        if hasattr(room, 'cost_owner'):
            room.cost_owner = 'landlord'
    
    # 5. 删除租约
    db.session.delete(tenancy)
    db.session.commit()

    # ===== Wiki 同步 =====
    try:
        if room:
            sync_room_page(room.id)
        sync_index_page()
    except Exception as e:
        print(f"Wiki sync error: {e}")

    flash(f'✅ 租约已删除（房间 {room.name if room else ""} 已恢复为空置，知识库已同步）', 'success')
    return redirect(url_for('tenancy.index'))


# ========== 全局模板函数 ==========
@bp.app_context_processor
def inject_tenancy_status():
    return {
        'get_tenancy_status': get_tenancy_status
    }

# routes/tenancy.py - 在文件末尾添加

@bp.route('/export')
def export_tenancies():
    """导出租约列表（Excel）"""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from datetime import datetime
    
    status_filter = request.args.get('status', 'all')
    
    # 获取租约数据
    all_tenancies = TenancyRecord.query.all()
    
    if status_filter == 'active':
        all_tenancies = [t for t in all_tenancies if t.status == 'active']
    elif status_filter == 'ended':
        all_tenancies = [t for t in all_tenancies if t.status == 'ended']
    elif status_filter == 'pending':
        all_tenancies = [t for t in all_tenancies if t.status == 'pending']
    
    # 按房间排序
    all_tenancies = sorted(all_tenancies, key=lambda t: (t.room.floor, t.room.sort_order))
    
    # 创建 Excel
    wb = Workbook()
    ws = wb.active
    ws.title = '租约列表'
    
    # 样式
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='22C55E', end_color='22C55E', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center')
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # 标题
    ws.merge_cells('A1:L1')
    ws['A1'] = f'租约列表 - {datetime.now().strftime("%Y-%m-%d %H:%M")}'
    ws['A1'].font = Font(size=16, bold=True)
    ws['A1'].alignment = Alignment(horizontal='center')
    
    # 表头
    headers = ['房间', '楼层', '租客', '电话', '开始日期', '结束日期', '月租金', '押金', '出账模式', '交租日', '状态', '备注']
    col_letters = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L']
    
    for i, header in enumerate(headers):
        cell = ws[f'{col_letters[i]}3']
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
    
    # 数据
    row = 4
    total_monthly_rent = 0
    total_deposit = 0
    
    for t in all_tenancies:
        ws[f'A{row}'] = t.room.name if t.room else '-'
        ws[f'B{row}'] = t.room.floor if t.room else 0
        ws[f'C{row}'] = t.tenant_name or '-'
        ws[f'D{row}'] = t.tenant_phone or '-'
        ws[f'E{row}'] = t.start_date.strftime('%Y-%m-%d') if t.start_date else '-'
        ws[f'F{row}'] = t.end_date.strftime('%Y-%m-%d') if t.end_date else '进行中'
        ws[f'G{row}'] = t.monthly_rent
        ws[f'H{row}'] = t.deposit or 0
        ws[f'I{row}'] = '按租期' if t.billing_mode == 'term' else '自然月'
        ws[f'J{row}'] = t.collection_day or '-'
        
        # 状态中文
        status_map = {'active': '进行中', 'ended': '已结束', 'pending': '待生效'}
        ws[f'K{row}'] = status_map.get(t.status, t.status)
        ws[f'L{row}'] = t.note or '-'
        
        total_monthly_rent += t.monthly_rent
        total_deposit += (t.deposit or 0)
        
        for col in col_letters:
            ws[f'{col}{row}'].border = border
            ws[f'{col}{row}'].alignment = Alignment(horizontal='center' if col in ['A','B','I','J','K'] else 'left')
        
        row += 1
    
    # 合计行
    ws[f'A{row}'] = '合计'
    ws[f'A{row}'].font = Font(bold=True)
    ws[f'G{row}'] = round(total_monthly_rent, 2)
    ws[f'H{row}'] = round(total_deposit, 2)
    ws[f'G{row}'].font = Font(bold=True)
    ws[f'H{row}'].font = Font(bold=True)
    
    # 列宽
    col_widths = {'A': 12, 'B': 8, 'C': 12, 'D': 14, 'E': 14, 'F': 14, 'G': 12, 'H': 12, 'I': 12, 'J': 10, 'K': 10, 'L': 20}
    for col, width in col_widths.items():
        ws.column_dimensions[col].width = width
    
    # 保存
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    filename = f'租约列表_{datetime.now().strftime("%Y%m%d")}.xlsx'
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )