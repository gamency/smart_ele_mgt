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

# routes/deposit.py - 在文件末尾添加

@bp.route('/export')
def export_deposits():
    """导出押金记录（Excel）"""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from datetime import datetime
    
    # 获取押金数据
    deposits = DepositRecord.query.join(
        TenancyRecord, DepositRecord.tenancy_id == TenancyRecord.id
    ).order_by(DepositRecord.created_at.desc()).all()
    
    # 创建 Excel
    wb = Workbook()
    ws = wb.active
    ws.title = '押金管理'
    
    # 样式
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='8B5CF6', end_color='8B5CF6', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center')
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # 标题
    ws.merge_cells('A1:J1')
    ws['A1'] = f'押金管理 - {datetime.now().strftime("%Y-%m-%d %H:%M")}'
    ws['A1'].font = Font(size=16, bold=True)
    ws['A1'].alignment = Alignment(horizontal='center')
    
    # 表头
    headers = ['房间', '租客', '押金金额', '收取日期', '退还日期', '退还金额', '扣除说明', '状态', '租约开始', '租约结束']
    col_letters = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']
    
    for i, header in enumerate(headers):
        cell = ws[f'{col_letters[i]}3']
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = border
    
    # 数据
    row = 4
    total_deposit = 0
    total_refunded = 0
    
    for d in deposits:
        tenancy = d.tenancy
        room = d.room
        
        ws[f'A{row}'] = room.name if room else '-'
        ws[f'B{row}'] = tenancy.tenant_name if tenancy else '-'
        ws[f'C{row}'] = d.amount
        ws[f'D{row}'] = d.received_date.strftime('%Y-%m-%d') if d.received_date else '-'
        ws[f'E{row}'] = d.refund_date.strftime('%Y-%m-%d') if d.refund_date else '-'
        ws[f'F{row}'] = d.refund_amount or 0
        ws[f'G{row}'] = d.deduction_note or '-'
        
        # 状态中文
        status_map = {'active': '持有中', 'refunded': '已退还', 'partial_refund': '部分退还'}
        ws[f'H{row}'] = status_map.get(d.status, d.status)
        ws[f'I{row}'] = tenancy.start_date.strftime('%Y-%m-%d') if tenancy and tenancy.start_date else '-'
        ws[f'J{row}'] = tenancy.end_date.strftime('%Y-%m-%d') if tenancy and tenancy.end_date else '进行中'
        
        total_deposit += d.amount
        if d.refund_amount:
            total_refunded += d.refund_amount
        
        for col in col_letters:
            ws[f'{col}{row}'].border = border
            ws[f'{col}{row}'].alignment = Alignment(horizontal='center' if col in ['A','B','H'] else 'right')
        
        row += 1
    
    # 合计行
    ws[f'A{row}'] = '合计'
    ws[f'A{row}'].font = Font(bold=True)
    ws[f'C{row}'] = round(total_deposit, 2)
    ws[f'F{row}'] = round(total_refunded, 2)
    ws[f'C{row}'].font = Font(bold=True)
    ws[f'F{row}'].font = Font(bold=True)
    
    # 列宽
    col_widths = {'A': 12, 'B': 12, 'C': 14, 'D': 14, 'E': 14, 'F': 14, 'G': 20, 'H': 10, 'I': 14, 'J': 14}
    for col, width in col_widths.items():
        ws.column_dimensions[col].width = width
    
    # 保存
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    filename = f'押金管理_{datetime.now().strftime("%Y%m%d")}.xlsx'
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )