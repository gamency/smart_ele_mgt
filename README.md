# 🏠 自建房分户用电管理系统

## 项目简介

一个完整的电力数据管理平台，专为自建房、出租屋等分户计电场景设计。系统集成了智能抄表、数据分析、对账核销、变更追溯等功能。

## ✨ 核心功能

### 🔍 智能数据采集
- **双模式录入**：支持手动录入 + AI智能识别（OCR拍照抄表）
- **多电表支持**：机械式、数字式、智能电表全覆盖
- **批量处理**：支持多房间连续拍照抄表

### 📊 数据分析统计
- **七种对账场景**：完整覆盖供电局账单与分户数据匹配
- **重叠区间检测**：自动检测并预警账单时间重叠
- **多维统计**：时间维度、空间维度、费用维度分析
- **可视化图表**：柱状图、折线图、饼图、热力图

### 🔐 数据安全审计
- **变更追溯系统**：完整记录所有数据修改历史
- **操作日志**：记录操作人、时间、IP地址
- **数据校验**：自动校验数据一致性和完整性

### 🎨 现代化界面
- **响应式设计**：适配PC端和移动端
- **现代化UI**：渐变色彩、卡片设计、清晰层级
- **实时更新**：下拉刷新、自动同步

## 🚀 快速开始

### 环境要求
- Python 3.9+
- pip 22.0+

### 安装步骤
```bash
# 1. 克隆项目
git clone <repository-url>
cd eletric_statistics

# 2. 安装依赖
pip install -r requirements.txt

# 3. 初始化数据库
python migrate_db.py

# 4. 启动应用
python app.py
```

### 访问地址
- 本地访问：http://localhost:5000
- 局域网访问：http://[你的IP]:5000

## 🏗️ 项目结构

```
eletric_statistics/
├── app.py                 # Flask应用入口
├── models.py             # 数据模型（13个表）
├── config.py             # 配置文件
├── requirements.txt      # 依赖包清单
├── routes/               # 业务路由模块
├── utils/                # 工具模块
├── templates/            # HTML模板
├── static/               # 静态资源
├── uploads/              # 文件上传目录
├── tests/                # 单元测试
└── Doc/                  # 文档目录
```

## 📋 数据库设计

### 核心数据表
- **rooms** - 房间信息表
- **meter_readings** - 抄表记录表（支持AI识别）
- **power_company_bills** - 供电局账单表
- **daily_stats** - 每日统计表
- **smart_readings** - 智能抄表记录
- **change_logs** - 变更日志表（审计追溯）

## 🔧 配置说明

### 服务器配置
修改 `config.py` 文件：
```python
class Config:
    SECRET_KEY = 'your-secret-key'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///electric_meter.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = 'uploads'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
```

### AI模型配置
系统支持多种AI模型：
- OCR识别：Tesseract + OpenCV
- 大模型辅助：可选配置
- 置信度阈值：可调整

## 📊 使用指南

### 1. 基础设置
1. 添加房间信息（楼层、名称、类型、单价）
2. 设置初始抄表读数
3. 配置抄表时间点（7个固定点位）

### 2. 日常操作
1. **数据录入**：手动录入或拍照识别
2. **账单管理**：录入供电局账单
3. **对账核销**：系统自动匹配对账
4. **统计分析**：查看各类统计报表

### 3. 智能抄表流程
```
拍摄电表照片 → 上传系统 → AI识别读数 → 
人工复核确认 → 自动入库 → 生成统计
```

## 🧪 测试验证

### 运行测试
```bash
# 运行所有测试
./run_tests.sh

# 运行特定测试
pytest tests/test_calc.py -v

# 生成覆盖率报告
pytest --cov=. --cov-report=html
```

### 测试覆盖
- 数据计算逻辑测试
- API接口功能测试
- 数据库操作测试
- UI交互测试

## 🔄 数据迁移

### 版本升级
```bash
# 1. 备份数据库
cp electric_meter.db electric_meter.db.backup.$(date +%Y%m%d)

# 2. 运行迁移脚本
python migrate_db.py

# 3. 验证数据完整性
python -c "from app import app; from models import db; db.create_all()"
```

### 迁移脚本
- `migrate_db.py` - 主迁移脚本
- `migrate_add_smart_fields.py` - 智能字段迁移
- `migrate_add_sync_logs.py` - 同步日志迁移

## 🚨 故障排除

### 常见问题

1. **应用无法启动**
   ```bash
   # 检查端口占用
   lsof -i :5000
   # 或更换端口
   python app.py --port 5001
   ```

2. **数据库错误**
   ```bash
   # 检查数据库文件
   ls -la electric_meter.db
   # 修复权限
   chmod 644 electric_meter.db
   ```

3. **OCR识别失败**
   - 确保图片清晰、光线充足
   - 调整拍照角度
   - 检查Tesseract安装

4. **内存不足**
   - 限制上传文件大小
   - 定期清理上传文件
   - 增加服务器内存

### 日志查看
```bash
# 查看应用日志（如果启用日志）
tail -f app.log

# 查看错误信息
# 检查控制台输出
```

## 📈 性能优化

### 数据库优化
```sql
-- 建议创建索引
CREATE INDEX idx_readings_date ON meter_readings(reading_date);
CREATE INDEX idx_stats_date ON daily_stats(stat_date);
CREATE INDEX idx_bills_period ON power_company_bills(period_start, period_end);
```

### 应用优化
- 启用Gzip压缩
- 配置静态文件缓存
- 使用CDN加速（生产环境）

## 🔮 未来计划

### 近期开发
- [ ] 移动端App深度集成
- [ ] 微信小程序版本
- [ ] 自动化报表生成
- [ ] 短信/邮件通知

### 长期规划
- [ ] 多租户SaaS版本
- [ ] 第三方支付集成
- [ ] 物联网设备接入
- [ ] 人工智能优化

## 📄 文档资源

### 技术文档
- `Doc/API文档.md` - 完整API接口文档
- `Doc/数据库设计.md` - 数据库详细设计
- `Doc/部署指南.md` - 生产环境部署

### 用户手册
- `Doc/用户操作手册.md` - 系统使用指南
- `Doc/管理员手册.md` - 系统管理指南

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📞 技术支持

- **问题反馈**：GitHub Issues
- **功能建议**：GitHub Discussions
- **文档查看**：`Doc/` 目录

## 📜 许可证

MIT License - 查看 [LICENSE](LICENSE) 文件了解详情。

---

**版本**：v2.0.0  
**最后更新**：2026年7月  
**维护团队**：电力管理系统开发组