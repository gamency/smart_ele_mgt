# 🏠 自建房分户用电管理系统

## 📊 系统概述
基于Flask的智能电费管理系统，专为多户出租房设计，支持电表抄表、费用计算、供电局对账和统计分析。

## 🚀 快速开始

### 环境要求
- Python 3.9+
- SQLite 3.35+

### 安装运行
```bash
# 1. 克隆项目
cd /mnt/ai-storage/eletric_statistics

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动应用
python app.py
# 访问: http://localhost:5000
```

### 生产部署
```bash
# 使用Gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 app:app

# 或使用系统服务
sudo systemctl start electric-meter
```

## 📁 项目结构
```
.
├── app.py              # Flask应用入口
├── models.py           # 数据模型 (7个表)
├── routes/             # 路由模块
│   ├── main.py        # 主页面、对账功能
│   ├── room.py        # 房间管理
│   ├── entry.py       # 数据录入
│   └── admin.py       # 系统管理
├── utils/              # 工具函数
│   ├── calc.py        # 电费计算核心
│   ├── estimation.py  # 用电估算
│   └── export.py      # Excel导出
├── templates/          # HTML模板 (16个)
├── static/             # 静态资源
└── electric_meter.db   # SQLite数据库
```

## 🗄️ 数据库表结构

### 核心表
1. **rooms** - 房间信息 (楼层、名称、电价、状态)
2. **meter_points** - 抄表点位 (7个固定时间)
3. **meter_readings** - 电表读数 (支持审计)
4. **daily_stats** - 每日统计 (用电量、费用)
5. **power_company_daily** - 供电局每日度数 (对账用)
6. **meter_changes** - 电表更换记录
7. **change_logs** - 变更审计日志

## 🔧 主要功能

### 1. 基础管理
- ✅ 房间信息管理 (增删改查)
- ✅ 电表数据录入 (7个时间点)
- ✅ 电表更换记录
- ✅ 楼层用电统计

### 2. 计算分析
- ✅ 精确用电量计算
- ✅ 缺失数据估算
- ✅ 跨期费用统计
- ✅ Excel报表导出

### 3. 对账系统 (新增)
- ✅ 供电局每日度数录入
- ✅ 自动对比系统统计
- ✅ 异常检测 (漏抄/偷电)
- ✅ 可视化图表展示

### 4. 系统管理
- ✅ 批量操作
- ✅ 数据备份
- ✅ 变更审计
- ✅ CLI命令支持

## 📊 对账逻辑

### 每日对账流程
```
1. 从供电局APP获取整栋总度数
2. 录入到 power_company_daily 表
3. 系统自动计算各户总和
4. 对比差额，判断状态:
   - 正常: 系统 ≥ 供电局 (含公共用电)
   - 异常: 系统 < 供电局 (可能漏抄)
   - 未录入: 等待数据
```

### 状态说明
- 🟢 **正常**: 系统统计略高于供电局 (合理)
- 🔴 **异常**: 系统统计低于供电局 (需检查)
- ⚪ **未录入**: 等待供电局数据

## 🛠️ 开发命令

### Flask CLI命令
```bash
# 重新计算房间用电
flask recalc --room-id=1 --from-date=2026-06-01

# 数据库初始化
flask db init
flask db migrate
flask db upgrade
```

### 数据维护
```bash
# 数据库备份
sqlite3 electric_meter.db ".backup backup_$(date +%Y%m%d).db"

# 清理临时文件
find . -name "*.pyc" -delete
find . -name "__pycache__" -type d -exec rm -rf {} +
```

## ⚙️ 配置说明

### 配置文件 (`config.py`)
```python
# 数据库配置
SQLALCHEMY_DATABASE_URI = 'sqlite:///electric_meter.db'
SQLALCHEMY_TRACK_MODIFICATIONS = False
SECRET_KEY = 'your-secret-key'  # 生产环境请修改

# SQLite多线程支持
SQLALCHEMY_ENGINE_OPTIONS = {
    'poolclass': NullPool,
    'connect_args': {'check_same_thread': False}
}
```

### 环境变量 (可选)
```bash
export FLASK_APP=app.py
export FLASK_ENV=production
export DATABASE_URL=sqlite:///electric_meter.db
```

## 📈 监控与维护

### 健康检查
```bash
# 检查服务状态
curl http://localhost:5000/health

# 检查数据库连接
sqlite3 electric_meter.db "SELECT count(*) FROM rooms;"
```

### 日志查看
```bash
# 应用日志
tail -f /var/log/electric-meter/app.log

# 错误日志
tail -f /var/log/electric-meter/error.log
```

## 🔍 故障排除

### 常见问题

1. **数据库连接失败**
   ```bash
   # 检查文件权限
   chmod 664 electric_meter.db
   chown www-data:www-data electric_meter.db
   ```

2. **导入依赖失败**
   ```bash
   # 更新pip
   pip install --upgrade pip
   # 重新安装
   pip install -r requirements.txt --no-cache-dir
   ```

3. **对账数据异常**
   - 检查供电局数据录入时间
   - 验证各户抄表完整性
   - 检查电表更换记录

### 调试模式
```python
# app.py 中启用调试
app.run(debug=True, host='0.0.0.0', port=5000)
```

## 📞 支持与贡献

### 问题反馈
1. 查看现有问题: `issues/`
2. 提交新问题: 描述复现步骤
3. 提供日志和截图

### 开发贡献
1. Fork项目
2. 创建功能分支
3. 提交Pull Request
4. 通过代码审查

## 📄 许可证
本项目仅供学习和内部使用。

## 📊 版本历史

### v1.2.0 (2026-06-29)
- ✅ 新增供电局每日对账功能
- ✅ 添加批量录入界面
- ✅ 集成Chart.js可视化
- ✅ 增强数据验证

### v1.1.0 (2026-06-25)
- ✅ 基础电费计算
- ✅ Excel报表导出
- ✅ 房间管理功能
- ✅ 审计日志系统

### v1.0.0 (2026-06-20)
- ✅ 初始版本发布
- ✅ 基础抄表功能
- ✅ 简单统计报表

---

**最后更新**: 2026-06-29  
**系统状态**: 🟢 运行正常  
**数据库大小**: 188KB  
**用户数量**: 支持无限房间  
**技术支持**: 内部维护