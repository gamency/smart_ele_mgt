# routes/expenses.py
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from models import db, Room, PublicExpense, RepairExpense
from datetime import datetime

bp = Blueprint('expenses', __name__, url_prefix='/expenses')


# ========== 公共支出 ==========
@bp.route('/public')
def public_index():
    """公共支出列表"""
    year = request.args.get('year', type=int, default=datetime.now().year)
    month = request.args.get('month', type=int)
    
    query = PublicExpense.query
    if year:
        query = query.filter(db.extract('year', PublicExpense.expense_date) == year)
    if month:
        query = query.filter(db.extract('month', PublicExpense.expense_date) == month)
    
    expenses = query.order_by(PublicExpense.expense_date.desc()).all()
    
    # 汇总
    total = sum(e.amount for e in expenses)
    
    return render_template('expenses/public.html', expenses=expenses, total=total, year=year, month=month, now=datetime.now())


@bp.route('/public/create', methods=['GET', 'POST'])
def public_create():
    """新增公共支出"""
    if request.method == 'POST':
        expense_type = request.form.get('expense_type')
        amount = request.form.get('amount', type=float)
        expense_date = datetime.strptime(request.form.get('expense_date'), '%Y-%m-%d').date()
        note = request.form.get('note')
        
        if not expense_type or not amount:
            flash('请填写完整信息', 'danger')
            return redirect(url_for('expenses.public_create'))
        
        expense = PublicExpense(
            expense_type=expense_type,
            amount=amount,
            expense_date=expense_date,
            note=note
        )
        db.session.add(expense)
        db.session.commit()
        
        flash('公共支出已添加', 'success')
        return redirect(url_for('expenses.public_index'))
    
    return render_template('expenses/public_create.html', now=datetime.now())


# ========== 维修费 ==========
@bp.route('/repair')
def repair_index():
    """维修费列表"""
    year = request.args.get('year', type=int, default=datetime.now().year)
    month = request.args.get('month', type=int)
    room_id = request.args.get('room_id', type=int)
    
    query = RepairExpense.query
    if year:
        query = query.filter(db.extract('year', RepairExpense.repair_date) == year)
    if month:
        query = query.filter(db.extract('month', RepairExpense.repair_date) == month)
    if room_id:
        query = query.filter(RepairExpense.room_id == room_id)
    
    expenses = query.order_by(RepairExpense.repair_date.desc()).all()
    
    # 汇总
    total = sum(e.amount for e in expenses)
    landlord_total = sum(e.amount for e in expenses if e.cost_owner == 'landlord')
    tenant_total = sum(e.amount for e in expenses if e.cost_owner == 'tenant')
    
    rooms = Room.query.filter_by(status='active').all()
    
    return render_template('expenses/repair.html', 
                         expenses=expenses, 
                         total=total, 
                         landlord_total=landlord_total,
                         tenant_total=tenant_total,
                         rooms=rooms,
                         year=year, 
                         month=month,
                         room_id=room_id,
                         now=datetime.now())


@bp.route('/repair/create', methods=['GET', 'POST'])
def repair_create():
    """新增维修费"""
    if request.method == 'POST':
        room_id = request.form.get('room_id', type=int)
        tenant_name = request.form.get('tenant_name')
        repair_item = request.form.get('repair_item')
        amount = request.form.get('amount', type=float)
        cost_owner = request.form.get('cost_owner')
        repair_date = datetime.strptime(request.form.get('repair_date'), '%Y-%m-%d').date()
        repair_person = request.form.get('repair_person')
        note = request.form.get('note')
        
        if not repair_item or not amount:
            flash('请填写完整信息', 'danger')
            return redirect(url_for('expenses.repair_create'))
        
        expense = RepairExpense(
            room_id=room_id,
            tenant_name=tenant_name,
            repair_item=repair_item,
            amount=amount,
            cost_owner=cost_owner or 'landlord',
            repair_date=repair_date,
            repair_person=repair_person,
            note=note
        )
        db.session.add(expense)
        db.session.commit()
        
        flash('维修费已添加', 'success')
        return redirect(url_for('expenses.repair_index'))
    
    rooms = Room.query.filter_by(status='active').all()
    return render_template('expenses/repair_create.html', rooms=rooms, now=datetime.now())


@bp.route('/repair/<int:expense_id>/delete', methods=['POST'])
def repair_delete(expense_id):
    """删除维修费"""
    expense = RepairExpense.query.get_or_404(expense_id)
    db.session.delete(expense)
    db.session.commit()
    flash('维修费已删除', 'success')
    return redirect(url_for('expenses.repair_index'))