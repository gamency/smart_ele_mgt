# 🏠 自建房分户用电管理系统 - 专业版

## 项目概述

**自建房分户用电管理系统**是一个完整的电力数据管理平台，专为自建房、出租屋、公寓等需要分户计电的场景设计。系统集成了数据采集、智能识别、统计分析、对账核销等功能，提供从数据录入到费用结算的全流程解决方案。

## 🎯 系统特色

### 🔍 核心亮点
- **双模式数据采集**：支持手动录入 + AI智能识别（OCR拍照抄表）
- **七种对账场景**：完整覆盖供电局账单与分户数据的各种匹配情况
- **重叠区间检测**：自动检测并预警账单时间重叠，防止数据冲突
- **变更追溯系统**：完整记录所有数据修改历史，支持审计追溯
- **现代化UI设计**：响应式布局，支持PC端和移动端访问

### 📊 业务场景覆盖
- 自建房多户出租电费分摊
- 公寓楼分层分户用电统计
- 商业店铺分户电费管理
- 工厂车间用电监控
- 学校宿舍电费管理

## 🏗️ 系统架构

### 技术栈
```
前端：HTML5 + CSS3 + JavaScript + Chart.js
后端：Python 3.9+ + Flask 3.1.2
数据库：SQLite 3.35+ (支持PostgreSQL迁移)
ORM：SQLAlchemy 2.0.40
AI组件：OCR识别 + 大模型辅助
```

### 项目结构
```
eletric_statistics/
├── app.py                 # Flask应用入口
├── config.py             # 配置文件
├── models.py             # 数据模型定义（13个表）
├── requirements.txt      # Python依赖包
├── run_tests.sh         # 测试脚本
│
├── routes/               # 业务路由模块
│   ├── main.py          # 主界面路由
│   ├── room.py          # 房间管理
│   ├── entry.py         # 数据录入
│   ├── admin.py         # 系统管理
│   ├── reconciliation.py # 对账核销（核心）
│   ├── smart_meter.py   # 智能抄表
│   ├── model_config.py  # 模型配置
│   └── token_stats.py   # 令牌统计
│
├── utils/                # 工具模块
│   ├── calc.py          # 核心计算逻辑
│   ├── ocr.py           # OCR识别
│   ├── ai_assistant.py  # AI辅助
│   └── validators.py    # 数据验证
│
├── templates/            # HTML模板
│   ├── base.html        # 基础模板
│   ├── index.html       # 首页
│   ├── reconciliation.html # 对账中心
│   ├── bill_history.html  # 账单历史
│   ├── room_detail.html   # 房间详情
│   ├── floor_stats.html   # 楼层统计
│   └── smart_meter.html   # 智能抄表
│
├── static/               # 静态资源
│   ├── css/
│   │   └── style.css    # 现代化CSS样式
│   ├── js/
│   │   └── charts.js    # 图表脚本
│   └── images/          # 图片资源
│
├── uploads/              # 文件上传目录
├── tests/                # 单元测试
├── Doc/                  # 文档目录
└── AI-assist/           # AI辅助工具
```

## 📋 数据库设计

### 核心数据表（13个表）

#### 1. 基础配置表
- **rooms** - 房间信息表（分户配置）
- **meter_points** - 抄表点位表（7个固定时间点）

#### 2. 数据记录表
- **meter_readings** - 抄表记录表（支持AI识别）
- **daily_stats** - 每日统计表（精确+估算用电）
- **power_company_bills** - 供电局账单表（区间总表）
- **power_company_daily** - 供电局日度表（逐日明细）

#### 3. 智能抄表表
- **smart_readings** - 智能抄表记录
- **system_config** - 系统配置表（AI模型配置）

#### 4. 审计追溯表
- **meter_changes** - 电表变更记录
- **change_logs** - 变更日志表（全表审计）

### 关键字段说明
```python
# 智能抄表增强字段（meter_readings表）
source = 'manual'/'ai'      # 数据来源
photo_path = '/uploads/...' # 照片存储路径
confidence = 0.95           # OCR置信度
batch_id = 'uuid'           # 同步批次号
model_type = 'ocr'/'llm'    # 识别模型类型
input_tokens = 1024         # AI输入令牌数
```

## 🚀 快速部署

### 环境要求
- Python 3.9+
- pip 22.0+
- 磁盘空间：100MB+（数据库+上传文件）
- 内存：512MB+（运行Flask应用）

### 一键安装
```bash
# 1. 克隆项目
git clone <repository-url>
cd eletric_statistics

# 2. 安装依赖
pip install -r requirements.txt

# 3. 初始化数据库
python migrate_db.py

# 4. 运行应用
python app.py
```

### 高级配置
```bash
# 生产环境部署（使用Gunicorn）
gunicorn -w 4 -b 0.0.0.0:5000 app:app

# 启用HTTPS
# 在config.py中配置SSL证书路径
```

## 🔧 核心功能详解

### 1. 智能抄表系统
```
拍照 → 上传 → OCR识别 → 人工复核 → 入库
    ↓
AI辅助识别 ← 大模型校验 ← 置信度判断
```

**支持的电表类型**：
- 机械式电表（转盘式）
- 数字式电表（液晶显示）
- 智能电表（带通讯接口）

### 2. 对账核销系统
**七种对账场景**：
1. **完整匹配**：账单区间完全匹配分户数据
2. **账单超范围**：账单区间大于分户数据区间
3. **数据超范围**：分户数据区间大于账单区间
4. **账单在前**：账单开始早于数据开始
5. **数据在前**：数据开始早于账单开始
6. **账单在后**：账单结束晚于数据结束
7. **数据在后**：数据结束晚于账单结束

### 3. 重叠区间检测
**自动检测逻辑**：
```python
# 检测新账单与已有账单的时间重叠
def check_overlap(new_start, new_end):
    existing = PowerCompanyBill.query.filter(
        (PowerCompanyBill.period_start <= new_end) &
        (PowerCompanyBill.period_end >= new_start)
    ).all()
    return len(existing) > 0
```

### 4. 变更追溯系统
**记录所有数据变更**：
- 修改时间、操作人
- 修改前后值对比
- 修改原因记录
- IP地址记录（可选）

## 📊 数据分析功能

### 统计维度
1. **时间维度**
   - 日统计、月统计、年统计
   - 同比、环比分析
   - 趋势预测

2. **空间维度**
   - 分楼层统计
   - 分房间类型统计
   - 分用电模式统计

3. **费用维度**
   - 电费分摊比例
   - 单价变化分析
   - 费用结构分析

### 可视化图表
- 柱状图：用电量排行
- 折线图：趋势变化
- 饼图：费用分摊
- 热力图：时间分布

## 🔐 权限管理

### 用户角色
- **管理员**：全系统权限
- **操作员**：数据录入、查询
- **查看员**：只读权限
- **审计员**：变更日志查看

### 权限控制
```python
# 基于角色的访问控制
def require_role(role):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if current_user.role != role:
                abort(403)
            return func(*args, **kwargs)
        return wrapper
    return decorator
```

## 🧪 测试策略

### 单元测试
```bash
# 运行所有测试
./run_tests.sh

# 运行特定模块测试
pytest tests/test_calc.py -v

# 生成测试报告
pytest --cov=. --cov-report=html
```

### 测试覆盖
- **数据计算测试**：验证核心计算逻辑
- **API接口测试**：验证接口响应
- **数据库测试**：验证数据一致性
- **UI功能测试**：验证用户交互

## 🔄 数据迁移

### 版本升级
```bash
# 1. 备份当前数据库
cp electric_meter.db electric_meter.db.backup.$(date +%Y%m%d)

# 2. 运行迁移脚本
python migrate_db.py

# 3. 验证数据完整性
python verify_data.py
```

### 迁移脚本说明
- `migrate_db.py` - 主迁移脚本
- `migrate_add_smart_fields.py` - 智能字段迁移
- `migrate_add_sync_logs.py` - 同步日志迁移

## 📈 性能优化

### 数据库优化
```sql
-- 创建索引
CREATE INDEX idx_meter_readings_date ON meter_readings(reading_date);
CREATE INDEX idx_daily_stats_date ON daily_stats(stat_date);
CREATE INDEX idx_bills_period ON power_company_bills(period_start, period_end);
```

### 缓存策略
- Redis缓存热点数据
- 内存缓存计算结果
- 文件缓存静态资源

### 查询优化
- 分页查询大数据集
- 延迟加载关联数据
- 批量操作减少事务

## 🚨 故障排除

### 常见问题

1. **数据库连接失败**
   ```bash
   # 检查数据库文件权限
   ls -la electric_meter.db
   chmod 644 electric_meter.db
   ```

2. **端口被占用**
   ```bash
   # 查找占用5000端口的进程
   lsof -i :5000
   # 或使用其他端口
   python app.py --port 5001
   ```

3. **OCR识别率低**
   - 调整拍照角度和光线
   - 使用更高分辨率的图片
   - 启用AI辅助校验

4. **内存不足**
   ```bash
   # 限制上传文件大小
   # 在config.py中设置
   MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
   ```

### 日志查看
```bash
# 查看应用日志
tail -f logs/app.log

# 查看错误日志
tail -f logs/error.log

# 查看访问日志
tail -f logs/access.log
```

## 🔧 维护指南

### 日常维护
1. **数据库备份**
   ```bash
   # 每日自动备份
   crontab -e
   # 添加：0 2 * * * /path/to/backup.sh
   ```

2. **日志清理**
   ```bash
   # 保留30天日志
   find logs/ -name "*.log" -mtime +30 -delete
   ```

3. **磁盘空间监控**
   ```bash
   # 监控上传目录大小
   du -sh uploads/
   ```

### 性能监控
- CPU使用率监控
- 内存使用监控
- 磁盘IO监控
- 网络流量监控

## 🔮 未来规划

### 短期计划（3个月）
- [ ] 移动端App深度集成
- [ ] 微信小程序版本
- [ ] 自动化报表生成
- [ ] 短信/邮件通知

### 中期计划（6个月）
- [ ] 多租户SaaS版本
- [ ] 第三方支付集成
- [ ] 智能预测算法
- [ ] API开放平台

### 长期计划（1年）
- [ ] 物联网设备接入
- [ ] 区块链存证
- [ ] 人工智能优化
- [ ] 国际化支持

## 📄 文档资源

### 技术文档
- `Doc/API文档.md` - 完整API接口文档
- `Doc/数据库设计.md` - 数据库详细设计
- `Doc/部署指南.md` - 生产环境部署指南
- `Doc/故障排除.md` - 常见问题解决方案

### 用户手册
- `Doc/用户操作手册.md` - 系统使用指南
- `Doc/管理员手册.md` - 系统管理指南
- `Doc/培训材料.md` - 新用户培训材料

## 🤝 贡献指南

### 开发流程
1. **环境准备**
   ```bash
   git clone <repo>
   cd eletric_statistics
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements-dev.txt
   ```

2. **代码规范**
   - 遵循PEP 8规范
   - 使用Black格式化
   - 添加类型注解
   - 编写单元测试

3. **提交规范**
   ```
   feat: 添加新功能
   fix: 修复bug
   docs: 文档更新
   style: 代码格式
   refactor: 代码重构
   test: 测试相关
   chore: 构建过程
   ```

### 代码审查
- 至少2人审查通过
- 通过所有测试用例
- 代码覆盖率不低于80%
- 文档更新完整

## 📞 技术支持

### 支持渠道
- **GitHub Issues**：技术问题反馈
- **Email**：support@electric-meter.com
- **微信群**：技术交流群（扫码加入）
- **文档中心**：在线帮助文档

### 服务等级协议（SLA）
- **响应时间**：工作日4小时内
- **解决时间**：严重问题24小时内
- **服务时间**：7×24小时监控
- **数据安全**：每日备份+异地容灾

## 📜 许可证

本项目采用 **MIT 许可证** - 查看 [LICENSE](LICENSE) 文件了解详情。

### 商业使用
如需商业使用或二次开发，请联系授权：
- 企业版授权
- 定制开发服务
- 技术支持合同
- 培训服务

## 🙏 致谢

感谢以下开源项目的支持：
- Flask & SQLAlchemy 团队
- Chart.js 图表库
- OpenCV & Tesseract OCR
- 所有贡献者

---

**项目维护**：电力管理系统开发团队  
**版本**：v2.0.0（专业版）  
**最后更新**：2026年7月  
**技术支持**：support@electric-meter.com