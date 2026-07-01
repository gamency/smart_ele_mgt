#!/usr/bin/env python3
"""
项目状态检查脚本
用于检查自建房分户用电管理系统的运行状态
"""

import os
import sys
import sqlite3
from datetime import datetime, timedelta
import subprocess

class ProjectHealthChecker:
    def __init__(self, project_path):
        self.project_path = project_path
        self.db_path = os.path.join(project_path, 'electric_meter.db')
        self.results = {
            'status': 'unknown',
            'checks': [],
            'issues': [],
            'recommendations': []
        }
    
    def run_all_checks(self):
        """运行所有健康检查"""
        print("🔍 开始项目健康检查...")
        print(f"项目路径: {self.project_path}")
        print("=" * 60)
        
        # 运行各项检查
        self.check_directory_structure()
        self.check_database_health()
        self.check_python_dependencies()
        self.check_recent_activity()
        self.check_data_consistency()
        self.check_configuration()
        
        # 生成报告
        self.generate_report()
    
    def check_directory_structure(self):
        """检查目录结构"""
        print("\n📁 检查目录结构...")
        
        required_dirs = ['routes', 'templates', 'static', 'utils']
        required_files = ['app.py', 'models.py', 'config.py', 'requirements.txt']
        
        all_good = True
        
        # 检查必要目录
        for dir_name in required_dirs:
            dir_path = os.path.join(self.project_path, dir_name)
            if os.path.isdir(dir_path):
                self.results['checks'].append(f"✅ 目录存在: {dir_name}")
            else:
                self.results['checks'].append(f"❌ 目录缺失: {dir_name}")
                self.results['issues'].append(f"缺失目录: {dir_name}")
                all_good = False
        
        # 检查必要文件
        for file_name in required_files:
            file_path = os.path.join(self.project_path, file_name)
            if os.path.isfile(file_path):
                file_size = os.path.getsize(file_path)
                self.results['checks'].append(f"✅ 文件存在: {file_name} ({file_size} bytes)")
            else:
                self.results['checks'].append(f"❌ 文件缺失: {file_name}")
                self.results['issues'].append(f"缺失文件: {file_name}")
                all_good = False
        
        # 检查数据库文件
        if os.path.isfile(self.db_path):
            db_size = os.path.getsize(self.db_path)
            self.results['checks'].append(f"✅ 数据库文件存在: electric_meter.db ({db_size} bytes)")
        else:
            self.results['checks'].append("❌ 数据库文件缺失")
            self.results['issues'].append("数据库文件不存在")
            all_good = False
        
        return all_good
    
    def check_database_health(self):
        """检查数据库健康状态"""
        print("\n🗄️ 检查数据库健康...")
        
        if not os.path.isfile(self.db_path):
            self.results['checks'].append("❌ 无法检查数据库: 文件不存在")
            return False
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 检查表结构
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = cursor.fetchall()
            table_names = [t[0] for t in tables]
            
            expected_tables = ['rooms', 'meter_points', 'meter_readings', 
                              'daily_stats', 'meter_changes', 'power_company_bills',
                              'change_logs', 'power_company_daily']
            
            for table in expected_tables:
                if table in table_names:
                    # 检查记录数
                    cursor.execute(f"SELECT COUNT(*) FROM {table}")
                    count = cursor.fetchone()[0]
                    self.results['checks'].append(f"✅ 表存在: {table} ({count} 条记录)")
                else:
                    self.results['checks'].append(f"❌ 表缺失: {table}")
                    self.results['issues'].append(f"数据库表缺失: {table}")
            
            # 检查最近活动
            today = datetime.now().date()
            week_ago = today - timedelta(days=7)
            
            cursor.execute("""
                SELECT COUNT(*) FROM meter_readings 
                WHERE reading_date >= ?
            """, (week_ago,))
            recent_readings = cursor.fetchone()[0]
            
            cursor.execute("""
                SELECT COUNT(*) FROM power_company_daily 
                WHERE record_date >= ?
            """, (week_ago,))
            recent_power_data = cursor.fetchone()[0]
            
            self.results['checks'].append(f"📊 最近7天抄表记录: {recent_readings} 条")
            self.results['checks'].append(f"📊 最近7天供电局数据: {recent_power_data} 条")
            
            conn.close()
            return True
            
        except sqlite3.Error as e:
            self.results['checks'].append(f"❌ 数据库连接失败: {str(e)}")
            self.results['issues'].append(f"数据库错误: {str(e)}")
            return False
    
    def check_python_dependencies(self):
        """检查Python依赖"""
        print("\n🐍 检查Python依赖...")
        
        req_file = os.path.join(self.project_path, 'requirements.txt')
        if not os.path.isfile(req_file):
            self.results['checks'].append("❌ 依赖文件不存在")
            return False
        
        try:
            # 读取requirements.txt
            with open(req_file, 'r') as f:
                requirements = f.read()
            
            self.results['checks'].append(f"✅ 依赖文件存在 ({len(requirements.splitlines())} 个依赖)")
            
            # 检查关键依赖
            key_deps = ['Flask', 'SQLAlchemy', 'openpyxl']
            for dep in key_deps:
                if dep in requirements:
                    self.results['checks'].append(f"✅ 关键依赖: {dep}")
                else:
                    self.results['checks'].append(f"⚠️ 可能缺少依赖: {dep}")
            
            return True
            
        except Exception as e:
            self.results['checks'].append(f"❌ 检查依赖失败: {str(e)}")
            return False
    
    def check_recent_activity(self):
        """检查最近活动"""
        print("\n📈 检查最近活动...")
        
        # 检查最近修改的文件
        try:
            result = subprocess.run(
                ['find', self.project_path, '-name', '*.py', '-o', '-name', '*.html', '-o', '-name', '*.js', '-o', '-name', '*.css'],
                capture_output=True,
                text=True
            )
            
            files = result.stdout.strip().split('\n')
            recent_files = []
            
            for file in files:
                if file:
                    try:
                        mtime = os.path.getmtime(file)
                        if datetime.now().timestamp() - mtime < 7 * 24 * 3600:  # 7天内
                            recent_files.append(file)
                    except:
                        pass
            
            self.results['checks'].append(f"📝 最近7天修改的文件: {len(recent_files)} 个")
            
            if recent_files:
                for file in recent_files[:5]:  # 显示最多5个
                    rel_path = os.path.relpath(file, self.project_path)
                    self.results['checks'].append(f"   - {rel_path}")
            
            return True
            
        except Exception as e:
            self.results['checks'].append(f"⚠️ 检查文件活动失败: {str(e)}")
            return False
    
    def check_data_consistency(self):
        """检查数据一致性"""
        print("\n🔗 检查数据一致性...")
        
        if not os.path.isfile(self.db_path):
            return False
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 检查房间与读数的关联
            cursor.execute("""
                SELECT COUNT(DISTINCT r.id) 
                FROM rooms r
                LEFT JOIN meter_readings mr ON r.id = mr.room_id
                WHERE mr.id IS NULL
            """)
            rooms_without_readings = cursor.fetchone()[0]
            
            if rooms_without_readings > 0:
                self.results['checks'].append(f"⚠️ {rooms_without_readings} 个房间没有抄表记录")
                self.results['recommendations'].append("检查房间数据录入完整性")
            
            # 检查供电局数据覆盖
            cursor.execute("""
                SELECT COUNT(DISTINCT record_date) 
                FROM power_company_daily 
                WHERE record_date >= date('now', '-30 days')
            """)
            power_data_days = cursor.fetchone()[0]
            
            self.results['checks'].append(f"📅 最近30天供电局数据: {power_data_days} 天")
            
            if power_data_days < 20:
                self.results['issues'].append("供电局数据录入不足")
                self.results['recommendations'].append("加强供电局数据录入")
            
            conn.close()
            return True
            
        except Exception as e:
            self.results['checks'].append(f"⚠️ 数据一致性检查失败: {str(e)}")
            return False
    
    def check_configuration(self):
        """检查配置文件"""
        print("\n⚙️ 检查配置文件...")
        
        config_file = os.path.join(self.project_path, 'config.py')
        if not os.path.isfile(config_file):
            self.results['checks'].append("❌ 配置文件不存在")
            return False
        
        try:
            with open(config_file, 'r') as f:
                config_content = f.read()
            
            # 检查关键配置
            checks = [
                ('SQLALCHEMY_DATABASE_URI', '数据库连接配置'),
                ('SECRET_KEY', '安全密钥'),
                ('SQLALCHEMY_ENGINE_OPTIONS', '数据库引擎配置')
            ]
            
            for key, desc in checks:
                if key in config_content:
                    self.results['checks'].append(f"✅ 配置存在: {desc}")
                else:
                    self.results['checks'].append(f"⚠️ 配置缺失: {desc}")
                    self.results['recommendations'].append(f"检查{desc}")
            
            # 检查硬编码密钥
            if "'electric-meter-secret-key-2026'" in config_content:
                self.results['checks'].append("⚠️ 使用硬编码密钥")
                self.results['recommendations'].append("生产环境请修改SECRET_KEY")
            
            return True
            
        except Exception as e:
            self.results['checks'].append(f"❌ 检查配置失败: {str(e)}")
            return False
    
    def generate_report(self):
        """生成检查报告"""
        print("\n" + "=" * 60)
        print("📋 健康检查报告")
        print("=" * 60)
        
        # 汇总状态
        issue_count = len(self.results['issues'])
        
        if issue_count == 0:
            self.results['status'] = 'healthy'
            status_emoji = '✅'
        elif issue_count <= 3:
            self.results['status'] = 'warning'
            status_emoji = '⚠️'
        else:
            self.results['status'] = 'critical'
            status_emoji = '❌'
        
        print(f"\n总体状态: {status_emoji} {self.results['status'].upper()}")
        
        # 显示检查项
        print(f"\n详细检查 ({len(self.results['checks'])} 项):")
        for check in self.results['checks']:
            print(f"  {check}")
        
        # 显示问题
        if self.results['issues']:
            print(f"\n发现的问题 ({len(self.results['issues'])} 个):")
            for issue in self.results['issues']:
                print(f"  • {issue}")
        
        # 显示建议
        if self.results['recommendations']:
            print(f"\n改进建议 ({len(self.results['recommendations'])} 条):")
            for rec in self.results['recommendations']:
                print(f"  → {rec}")
        
        # 生成总结
        print("\n" + "=" * 60)
        print("📊 检查总结")
        print("=" * 60)
        
        summary = f"""
项目状态总结:
• 检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
• 项目路径: {self.project_path}
• 总体状态: {self.results['status'].upper()} {status_emoji}
• 发现问题: {len(self.results['issues'])} 个
• 改进建议: {len(self.results['recommendations'])} 条

建议操作:
"""
        
        if self.results['status'] == 'healthy':
            summary += "✅ 项目状态良好，继续保持！\n"
        elif self.results['status'] == 'warning':
            summary += "⚠️ 项目有小问题，建议近期处理\n"
        else:
            summary += "❌ 项目有严重问题，需要立即处理\n"
        
        print(summary)
        
        # 保存报告到文件
        report_file = os.path.join(self.project_path, 'health_report.txt')
        with open(report_file, 'w') as f:
            f.write(f"# 项目健康检查报告\n")
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"项目路径: {self.project_path}\n")
            f.write(f"总体状态: {self.results['status'].upper()}\n\n")
            
            f.write("## 详细检查\n")
            for check in self.results['checks']:
                f.write(f"- {check}\n")
            
            if self.results['issues']:
                f.write("\n## 发现问题\n")
                for issue in self.results['issues']:
                    f.write(f"- {issue}\n")
            
            if self.results['recommendations']:
                f.write("\n## 改进建议\n")
                for rec in self.results['recommendations']:
                    f.write(f"- {rec}\n")
        
        print(f"\n📄 详细报告已保存到: {report_file}")

def main():
    """主函数"""
    # 获取项目路径
    if len(sys.argv) > 1:
        project_path = sys.argv[1]
    else:
        project_path = os.path.dirname(os.path.abspath(__file__))
    
    # 验证路径
    if not os.path.isdir(project_path):
        print(f"错误: 路径不存在或不是目录: {project_path}")
        sys.exit(1)
    
    # 运行检查
    checker = ProjectHealthChecker(project_path)
    checker.run_all_checks()

if __name__ == "__main__":
    main()