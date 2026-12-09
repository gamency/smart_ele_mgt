# L1 卡:开发与维护指南
- L0 ID: D18
- 原文:Doc/DEVELOPMENT_GUIDE.md(403 行)

## 章节结构
- 开发环境设置
- 🔧 核心模块详解
- 🧪 测试策略
- 🔄 数据库迁移
- 📊 监控指标
- 🚨 故障处理
- 🔧 维护任务
- 📈 性能优化
- 🔍 调试技巧
- 📚 学习资源

## 关键内容
- 环境:venv 隔离 + pip install -r requirements.txt,开发依赖 pytest/pytest-cov/black/flake8
- 代码规范:black 格式化、flake8 --max-line-length=120 --ignore=E203,W503、mypy 可选
- 计算引擎 utils/calc.py:get_building_cross_usage(跨期实际用电,处理电表更换/数据缺失)、get_building_daily_total(整栋日总,对账用)、recalculate_from_date(CLI 重算);规则=精确计算优先、缺失按历史模式估算、支持任意跨期
- 对账系统 routes/main.py:get_daily_compare(days=7) 三步=系统统计→查 PowerCompanyDaily→算差额;状态 normal(系统≥供电局,容差-0.01,含公共用电)/danger(系统<供电局)/missing(未录入)
- 数据模型:models.py 新增 DailyStat.estimation_note(记录估算原因)、PowerCompanyDaily(record_date 唯一索引、total_kwh)
- 测试:单元 tests/test_calculations.py(日总计算、对账正常/异常/边界)、集成 tests/test_integration.py(创建房间→录入抄表→录入供电局→对账→导出)、性能 sqlite3 查询计时 + ab 压测
- 迁移:flask db migrate/upgrade;迁移脚本 fill_estimation_notes.py 为历史估算数据回填估算说明
- 监控:业务指标=对账成功率/抄表完整率/异常率;系统指标 API P95<500ms、内存<80%;结构化日志记录对账结果与差额
- 故障处理:对账不一致诊断四步(录入时间/抄表完整性/电表更换记录/估算比例)后 flask recalc 全量重算;紧急恢复=备份恢复 + git 回滚 + 迁移重放
- 维护节奏:每日(健康检查/备份/清临时文件)、每周(周报表/VACUUM/日志轮转)、每月(月度账单/归档3个月/依赖更新);优化=连接池、flask_caching 缓存、关键索引、前端懒加载与分页

## 领域线索(供事件风暴用)
- 业务术语:抄表、供电局对账、漏抄/偷电、估算用电、电表更换、跨期计算
- 聚合候选:DailyStat(日统计)、PowerCompanyDaily(供电局日度)、MeterReading(抄表读数)、Room
- 上下文候选:对账上下文(与供电局外部数据比对)、计算上下文(calc.py)
- 事件候选:对账完成、对账异常告警、数据重算、估算数据生成

## 关联文档
- PROJECT_ANALYSIS.md — 同一现有系统的另一视角(本指南讲运维操作)
- initialsystemdetail.md — 同为系统功能说明,本指南补充操作细节
- DEVELOPMENT_CHECKLIST.md — 其测试/部署清单引用本指南的环境设置与代码规范
