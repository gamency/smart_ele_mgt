from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from datetime import datetime

def export_room_bill(room, stats, start_date, end_date, readings_data):
    """导出单户账单Excel"""
    wb = Workbook()
    ws = wb.active
    ws.title = f"{room.name}用电账单"
    
    # 标题
    ws.merge_cells('A1:K1')
    ws['A1'] = f'{room.name} 用电账单'
    ws['A1'].font = Font(size=16, bold=True)
    ws['A1'].alignment = Alignment(horizontal='center')
    
    ws.merge_cells('A2:K2')
    ws['A2'] = f'统计周期：{start_date} 至 {end_date}'
    ws['A2'].alignment = Alignment(horizontal='center')
    
    # 汇总
    ws['A4'] = '本月用电总量：'
    ws['B4'] = f"{stats['total_kwh']} 度"
    ws['A5'] = '本月电费：'
    ws['B5'] = f"¥{stats['total_cost']}"
    ws['A6'] = '电价：'
    ws['B6'] = f"¥{room.price_per_kwh}/度"
    
    # 表头
    headers = ['日期', '00:00', '10:00', '12:00', '15:00', '18:00', '21:00', '24:00', '日总(度)', '电费(元)', '状态']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=8, column=col, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color='CCCCCC', end_color='CCCCCC', fill_type='solid')
    
    # 数据行
    row = 9
    for data in readings_data:
        ws.cell(row=row, column=1, value=str(data['date']))
        for i, pt in enumerate([1,2,3,4,5,6,7], 2):
            val = data['readings'].get(pt, '')
            ws.cell(row=row, column=i, value=val if val else '—')
        ws.cell(row=row, column=9, value=data['total_kwh'])
        ws.cell(row=row, column=10, value=data['total_cost'])
        status_map = {'complete': '完整', 'partial': '部分', 'missing': '漏抄'}
        ws.cell(row=row, column=11, value=status_map.get(data['status'], data['status']))
        row += 1
    
    # 合计行
    ws.cell(row=row, column=1, value='合计').font = Font(bold=True)
    ws.cell(row=row, column=9, value=stats['total_kwh']).font = Font(bold=True)
    ws.cell(row=row, column=10, value=stats['total_cost']).font = Font(bold=True)
    
    return wb