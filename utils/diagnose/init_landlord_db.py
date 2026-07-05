#!/usr/bin/env python3
"""
数据库初始化脚本
初始化房东管理系统的数据库表和数据
"""

import os
import sys
from datetime import datetime, date, timedelta

# 添加项目路径
sys.path.insert(0, '/mnt/ai-storage/eletric_statistics')

from app import create_app
from models import db, ExpenseCategory, init_landlord_data

def init_database():
    """初始化数据库"""
    print("🔧 开始初始化数据库...")
    
    # 创建应用上下文
    app = create_app()
    
    with app.app_context():
        try:
            print("1. 创建数据库表...")
            db.create_all()
            print("   ✅ 表结构创建完成")
            
            print("2. 初始化费用分类...")
            init_landlord_data()
            print("   ✅ 费用分类初始化完成")
            
            print("3. 验证数据完整性...")
            
            # 检查费用分类
            categories = ExpenseCategory.query.all()
            print(f"   ✅ 费用分类数量: {len(categories)}")
            
            # 检查房间表是否有新增字段
            from sqlalchemy import inspect
            inspector = inspect(db.engine)
            room_columns = [col['name'] for col in inspector.get_columns('rooms')]
            
            new_fields = ['monthly_rent', 'deposit_standard', 'area', 'configuration_notes', 'photos']
            for field in new_fields:
                if field in room_columns:
                    print(f"   ✅ 房间表字段 {field} 存在")
                else:
                    print(f"   ❌ 房间表字段 {field} 缺失")
            
            # 检查新表
            new_tables = ['tenants', 'leases', 'rent_payments', 'expense_categories', 
                         'expenses', 'room_configurations', 'maintenance_records',
                         'deposit_settlements', 'deposit_deductions', 'utility_bills', 'notifications']
            
            existing_tables = inspector.get_table_names()
            for table in new_tables:
                if table in existing_tables:
                    print(f"   ✅ 表 {table} 存在")
                else:
                    print(f"   ❌ 表 {table} 缺失")
            
            print("\n🎉 数据库初始化完成！")
            print("\n📊 数据库状态:")
            print(f"   总表数量: {len(existing_tables)}")
            print(f"   费用分类: {len(categories)}")
            
            # 显示示例数据
            print("\n📋 费用分类示例:")
            for cat in categories[:5]:  # 显示前5个
                print(f"   - {cat.name} ({cat.type})")
            
            if len(categories) > 5:
                print(f"   ... 还有 {len(categories)-5} 个分类")
            
        except Exception as e:
            print(f"❌ 数据库初始化失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    return True

def test_models():
    """测试模型功能"""
    print("\n🧪 测试模型功能...")
    
    app = create_app()
    
    with app.app_context():
        try:
            # 测试Room模型的新字段
            from models import Room
            sample_room = Room(
                name='测试房间',
                floor=1,
                monthly_rent=1500.0,
                deposit_standard=3000.0,
                area=25.5,
                configuration_notes='测试配置说明',
                initial_date=date.today(),
                initial_reading=0.0
            )
            
            print("1. 测试Room模型:")
            print(f"   标准租金: ¥{sample_room.monthly_rent}")
            print(f"   标准押金: ¥{sample_room.deposit_standard}")
            print(f"   面积: {sample_room.area}㎡")
            print(f"   配置说明: {sample_room.configuration_notes}")
            print(f"   是否已出租: {sample_room.is_occupied}")
            print(f"   出租状态: {sample_room.occupancy_status}")
            
            # 测试Tenant模型
            from models import Tenant
            sample_tenant = Tenant(
                name='测试租客',
                phone='13800138000',
                id_number='440101199001011234'
            )
            
            print("\n2. 测试Tenant模型:")
            print(f"   姓名: {sample_tenant.name}")
            print(f"   电话: {sample_tenant.phone}")
            print(f"   身份证: {sample_tenant.id_number}")
            
            # 测试Lease模型
            from models import Lease
            sample_lease = Lease(
                start_date=date.today(),
                end_date=date.today() + timedelta(days=365),
                rent_amount=1500.0,
                deposit_amount=3000.0,
                contract_number='TEST202406001'
            )
            
            print("\n3. 测试Lease模型:")
            print(f"   租金: ¥{sample_lease.rent_amount}/月")
            print(f"   押金: ¥{sample_lease.deposit_amount}")
            print(f"   合同编号: {sample_lease.contract_number}")
            print(f"   剩余天数: {sample_lease.days_remaining}")
            print(f"   支付状态: {sample_lease.payment_status}")
            
            print("\n✅ 模型功能测试通过")
            
        except Exception as e:
            print(f"❌ 模型测试失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    return True

def create_sample_data():
    """创建示例数据"""
    print("\n📝 创建示例数据...")
    
    app = create_app()
    
    with app.app_context():
        try:
            from models import Room, Tenant, Lease, RentPayment, Expense, ExpenseCategory
            
            # 检查是否已有数据
            if Room.query.count() > 0:
                print("   数据库已有数据，跳过示例数据创建")
                return True
            
            print("1. 创建示例房间...")
            rooms = []
            for i in range(1, 6):
                room = Room(
                    name=f'10{i}室',
                    floor=1,
                    monthly_rent=1500.0 + i * 100,
                    deposit_standard=3000.0 + i * 200,
                    area=25.0 + i * 2,
                    configuration_notes=f'标准配置，带空调、热水器、床、衣柜',
                    initial_date=date.today() - timedelta(days=30),
                    initial_reading=i * 100.0
                )
                db.session.add(room)
                rooms.append(room)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(rooms)} 个示例房间")
            
            print("2. 创建示例租客...")
            tenants = []
            tenant_names = ['张三', '李四', '王五', '赵六', '钱七']
            
            for i, name in enumerate(tenant_names):
                tenant = Tenant(
                    name=name,
                    phone=f'1380013800{i}',
                    id_number=f'44010119900101123{i}',
                    wechat=f'wx_{name}',
                    emergency_contact=f'紧急联系人{i}',
                    emergency_phone=f'1390013900{i}'
                )
                db.session.add(tenant)
                tenants.append(tenant)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(tenants)} 个示例租客")
            
            print("3. 创建示例租约...")
            leases = []
            for i in range(3):  # 创建3个租约
                lease = Lease(
                    room_id=rooms[i].id,
                    tenant_id=tenants[i].id,
                    start_date=date.today() - timedelta(days=30),
                    end_date=date.today() + timedelta(days=335),
                    contract_number=f'HT20240600{i+1}',
                    rent_amount=rooms[i].monthly_rent,
                    deposit_amount=rooms[i].deposit_standard,
                    status='active'
                )
                db.session.add(lease)
                leases.append(lease)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(leases)} 个示例租约")
            
            print("4. 创建示例租金支付记录...")
            for lease in leases:
                payment = RentPayment(
                    lease_id=lease.id,
                    tenant_id=lease.tenant_id,
                    payment_date=date.today().replace(day=1),
                    amount=lease.rent_amount,
                    period_start=date.today().replace(day=1),
                    period_end=(date.today().replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1),
                    payment_method='wechat',
                    status='paid'
                )
                db.session.add(payment)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(leases)} 条租金支付记录")
            
            print("5. 创建示例支出记录...")
            categories = ExpenseCategory.query.limit(3).all()
            for i, category in enumerate(categories):
                expense = Expense(
                    category_id=category.id,
                    expense_date=date.today(),
                    amount=500.0 + i * 200,
                    description=f'{category.name}示例支出',
                    payment_method='bank',
                    status='paid'
                )
                db.session.add(expense)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(categories)} 条支出记录")
            
            print("\n🎉 示例数据创建完成！")
            print("\n📊 数据统计:")
            print(f"   房间数量: {Room.query.count()}")
            print(f"   租客数量: {Tenant.query.count()}")
            print(f"   租约数量: {Lease.query.count()}")
            print(f"   租金支付记录: {RentPayment.query.count()}")
            print(f"   支出记录: {Expense.query.count()}")
            
        except Exception as e:
            print(f"❌ 创建示例数据失败: {str(e)}")
            import traceback
            traceback.print_exc()
            db.session.rollback()
            return False
    
    return True

def main():
    """主函数"""
    print("=" * 60)
    print("🏠 房东管理系统 - 数据库初始化工具")
    print("=" * 60)
    
    # 检查是否在项目目录
    if not os.path.exists('/mnt/ai-storage/eletric_statistics/app.py'):
        print("❌ 错误：请在项目目录下运行此脚本")
        return
    
    # 执行初始化步骤
    if not init_database():
        return
    
    if not test_models():
        return
    
    # 询问是否创建示例数据
    response = input("\n是否创建示例数据？(y/n): ")
    if response.lower() == 'y':
        if create_sample_data():
            print("\n✅ 所有初始化步骤完成！")
            print("\n🚀 现在可以启动应用:")
            print("   python app.py")
            print("\n🌐 访问房东管理界面:")
            print("   http://localhost:5000/landlord")
        else:
            print("\n⚠️ 示例数据创建失败，但数据库已初始化")
    else:
        print("\n✅ 数据库初始化完成！")
        print("\n🚀 现在可以启动应用:")
        print("   python app.py")
    
    print("\n📚 下一步:")
    print("   1. 运行 'python app.py' 启动应用")
    print("   2. 访问 http://localhost:5000/landlord")
    print("   3. 开始添加房间、租客和租约")
    print("   4. 使用房东管理功能跟踪收支")

if __name__ == '__main__':
    main()