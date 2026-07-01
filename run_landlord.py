#!/usr/bin/env python3
"""
房东管理系统 - 应用启动脚本
自动初始化数据库并启动应用
"""

import os
import sys
import subprocess
from datetime import datetime

def check_dependencies():
    """检查依赖"""
    print("🔍 检查依赖...")
    
    required_packages = [
        'Flask==3.1.2',
        'Flask-SQLAlchemy==3.1.1',
        'SQLAlchemy==2.0.40',
        'Flask-Migrate==4.1.0',
        'openpyxl==3.1.5'
    ]
    
    try:
        import flask, sqlalchemy, flask_sqlalchemy, flask_migrate, openpyxl
        print("✅ 所有依赖已安装")
        return True
    except ImportError as e:
        print(f"❌ 缺少依赖: {e}")
        print("正在安装依赖...")
        
        # 安装依赖
        for package in required_packages:
            package_name = package.split('==')[0]
            print(f"安装 {package_name}...")
            result = subprocess.run(['pip', 'install', package], 
                                  capture_output=True, text=True)
            if result.returncode != 0:
                print(f"安装 {package_name} 失败: {result.stderr}")
                return False
        
        print("✅ 依赖安装完成")
        return True

def init_database():
    """初始化数据库"""
    print("\n🗄️ 初始化数据库...")
    
    # 删除旧的数据库文件
    db_file = 'electric_meter.db'
    if os.path.exists(db_file):
        backup_file = f'{db_file}.backup.{datetime.now().strftime("%Y%m%d_%H%M%S")}'
        os.rename(db_file, backup_file)
        print(f"✅ 旧数据库已备份为: {backup_file}")
    
    # 导入应用
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    
    try:
        from app import create_app
        from models import db, MeterPoint, init_landlord_data
        
        app = create_app()
        
        with app.app_context():
            # 创建所有表
            print("创建数据库表...")
            db.create_all()
            print("✅ 表结构创建完成")
            
            # 初始化抄表点位
            print("初始化抄表点位...")
            if MeterPoint.query.first() is None:
                points = [
                    (1, '00:00', 1), (2, '10:00', 2), (3, '12:00', 3),
                    (4, '15:00', 4), (5, '18:00', 5), (6, '21:00', 6), (7, '24:00', 7)
                ]
                for pid, name, sort in points:
                    db.session.add(MeterPoint(id=pid, point_name=name, sort_order=sort))
                db.session.commit()
                print("✅ 抄表点位初始化完成")
            
            # 初始化房东数据
            print("初始化房东数据...")
            init_landlord_data()
            print("✅ 房东数据初始化完成")
            
            # 验证数据
            from models import ExpenseCategory, Room
            categories = ExpenseCategory.query.count()
            print(f"✅ 费用分类数量: {categories}")
            
            # 检查Room表的新字段
            room = Room(
                name='测试房间',
                floor=1,
                monthly_rent=1500.0,
                deposit_standard=3000.0,
                area=25.5,
                configuration_notes='测试',
                initial_date=datetime.now().date(),
                initial_reading=0.0
            )
            db.session.add(room)
            db.session.commit()
            
            # 验证字段
            saved_room = Room.query.filter_by(name='测试房间').first()
            if saved_room:
                print(f"✅ Room表新字段验证:")
                print(f"   月租金: ¥{saved_room.monthly_rent}")
                print(f"   标准押金: ¥{saved_room.deposit_standard}")
                print(f"   面积: {saved_room.area}㎡")
                print(f"   配置说明: {saved_room.configuration_notes}")
                
                # 清理测试数据
                db.session.delete(saved_room)
                db.session.commit()
            
            return True
            
    except Exception as e:
        print(f"❌ 数据库初始化失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def create_sample_data():
    """创建示例数据"""
    print("\n📝 创建示例数据...")
    
    try:
        from app import create_app
        from models import db, Room, Tenant, Lease, RentPayment, Expense, ExpenseCategory
        from datetime import date, timedelta
        
        app = create_app()
        
        with app.app_context():
            # 检查是否已有数据
            if Room.query.count() > 0:
                print("数据库已有数据，跳过示例数据创建")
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
                    configuration_notes=f'{i}号房间，标准配置',
                    initial_date=date.today() - timedelta(days=30),
                    initial_reading=i * 100.0
                )
                db.session.add(room)
                rooms.append(room)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(rooms)} 个示例房间")
            
            print("2. 创建示例租客...")
            tenants = []
            tenant_data = [
                {'name': '张三', 'phone': '13800138001', 'id': '440101199001011231'},
                {'name': '李四', 'phone': '13800138002', 'id': '440101199001011232'},
                {'name': '王五', 'phone': '13800138003', 'id': '440101199001011233'},
                {'name': '赵六', 'phone': '13800138004', 'id': '440101199001011234'},
                {'name': '钱七', 'phone': '13800138005', 'id': '440101199001011235'}
            ]
            
            for data in tenant_data:
                tenant = Tenant(
                    name=data['name'],
                    phone=data['phone'],
                    id_number=data['id'],
                    wechat=f'wx_{data["name"]}',
                    emergency_contact=f'{data["name"]}家人',
                    emergency_phone=f'1390013900{data["phone"][-1]}'
                )
                db.session.add(tenant)
                tenants.append(tenant)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(tenants)} 个示例租客")
            
            print("3. 创建示例租约...")
            leases = []
            for i in range(3):
                lease = Lease(
                    room_id=rooms[i].id,
                    tenant_id=tenants[i].id,
                    start_date=date.today() - timedelta(days=30),
                    end_date=date.today() + timedelta(days=335),
                    contract_number=f'HT{date.today().strftime("%Y%m")}00{i+1}',
                    rent_amount=rooms[i].monthly_rent,
                    deposit_amount=rooms[i].deposit_standard,
                    payment_day=5,
                    status='active'
                )
                db.session.add(lease)
                leases.append(lease)
            
            db.session.commit()
            print(f"   ✅ 创建 {len(leases)} 个示例租约")
            
            print("4. 创建示例租金支付...")
            for lease in leases:
                payment = RentPayment(
                    lease_id=lease.id,
                    tenant_id=lease.tenant_id,
                    payment_date=date.today().replace(day=5),
                    amount=lease.rent_amount,
                    period_start=date.today().replace(day=1),
                    period_end=(date.today().replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1),
                    payment_method='wechat',
                    status='paid'
                )
                db.session.add(payment)
            
            db.session.commit()
            print(f"   ✅ 创建租金支付记录")
            
            print("5. 创建示例支出...")
            categories = ExpenseCategory.query.filter(
                ExpenseCategory.type.in_(['public', 'maintenance'])
            ).limit(3).all()
            
            for i, category in enumerate(categories):
                expense = Expense(
                    category_id=category.id,
                    expense_date=date.today(),
                    amount=300.0 + i * 150,
                    description=f'{category.name} - 示例支出',
                    payment_method='bank',
                    status='paid'
                )
                db.session.add(expense)
            
            db.session.commit()
            print(f"   ✅ 创建支出记录")
            
            print("\n📊 数据统计:")
            print(f"   房间: {Room.query.count()} 间")
            print(f"   租客: {Tenant.query.count()} 位")
            print(f"   租约: {Lease.query.count()} 个")
            print(f"   租金支付: {RentPayment.query.count()} 条")
            print(f"   支出: {Expense.query.count()} 条")
            
            return True
            
    except Exception as e:
        print(f"❌ 创建示例数据失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def start_application():
    """启动应用"""
    print("\n🚀 启动应用...")
    
    # 设置环境变量
    os.environ['FLASK_APP'] = 'app.py'
    os.environ['FLASK_ENV'] = 'development'
    
    print("=" * 60)
    print("🏠 房东管理系统已启动！")
    print("=" * 60)
    print("\n🌐 访问地址:")
    print("   主界面: http://localhost:5000")
    print("   房东管理: http://localhost:5000/landlord")
    print("   电费管理: http://localhost:5000")
    print("\n📋 默认数据:")
    print("   • 5个示例房间 (101-105室)")
    print("   • 5个示例租客")
    print("   • 3个活跃租约")
    print("   • 示例收支记录")
    print("\n🛠️ 管理功能:")
    print("   • 租客管理: 添加、编辑、删除租客")
    print("   • 租约管理: 创建、续约、终止租约")
    print("   • 租金管理: 记录租金支付")
    print("   • 支出管理: 记录各项支出")
    print("   • 仪表板: 查看收支统计")
    print("\n⏸️ 按 Ctrl+C 停止应用")
    print("=" * 60)
    
    # 启动Flask应用
    try:
        subprocess.run(['python', 'app.py'])
    except KeyboardInterrupt:
        print("\n👋 应用已停止")
    except Exception as e:
        print(f"❌ 应用启动失败: {str(e)}")

def main():
    """主函数"""
    print("=" * 60)
    print("🏠 房东管理系统 - 一键部署工具")
    print("=" * 60)
    
    # 检查当前目录
    if not os.path.exists('app.py'):
        print("❌ 错误：请在项目目录下运行此脚本")
        print("当前目录:", os.getcwd())
        return
    
    # 执行部署步骤
    if not check_dependencies():
        return
    
    if not init_database():
        return
    
    # 创建示例数据
    print("\n创建示例数据...")
    if not create_sample_data():
        print("⚠️ 示例数据创建失败，但应用仍可启动")
    
    # 启动应用
    start_application()

if __name__ == '__main__':
    main()