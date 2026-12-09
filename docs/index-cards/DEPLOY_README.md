# L1 卡:供电局逐日对账系统 - 部署说明
- L0 ID: D15
- 原文:Doc/DEPLOY_README.md(113 行)

## 章节结构
- 一、文件清单
- 二、部署步骤
- 三、使用流程
- 四、核心修复说明
- 五、验证

## 关键内容
- 部署"供电局逐日对账"功能:替换 models.py(新增 PowerCompanyDaily 表)、calc.py(修复 exact_kwh 计算)、app.py(注册 reconciliation 蓝图);新增 routes/reconciliation.py、3 个模板(对账中心/单日录入/批量录入)、recalculate_history.py 重算脚本。
- 手动改动两处:base.html 导航栏加"🔌 供电局对账"入口;main.py 首页对账卡片改为引导到对账中心。
- 部署五步:①备份数据库(cp electric_meter.db 加日期后缀)②复制文件 ③数据库迁移(开发环境删库重建;生产用 Flask-Migrate:flask db init/migrate/upgrade)④运行 recalculate_history.py 从 initial_date 起重算所有房间 DailyStat ⑤启动服务。
- 使用流程"两入口并存":首页"录入供电局账单"写 PowerCompanyBill(月度总账备份);导航栏对账中心写 PowerCompanyDaily(精确逐日比对),支持时间范围选择+单日/批量录入。
- 对账图例:蓝线=供电局数据、绿线=系统精确读数(真实电表走字)、灰虚线=系统含估算(参考)、红色背景=偏差异常。
- 核心修复 exact_kwh:修复前仅"连续点位"算 exact,跳点合并(如 00:00→24:00 缺中间点)被算成 estimated,导致 exact_kwh=0;修复后只要有≥2 个读数,读数差即为精确(跳点只标注缺失),exact_kwh=真实值、estimated_kwh=0(除非完全漏抄)。
- 验证方法:查某日 DailyStat,预期 exact_kwh≈total_kwh、estimated_kwh=0。

## 领域线索(供事件风暴用)
- 业务术语:供电局账单、逐日对账、抄表点位(meter_points)、跳点合并、偏差异常、精确读数 vs 估算读数。
- 聚合候选:对账记录(PowerCompanyDaily)、每日统计(DailyStat)、供电局账单(PowerCompanyBill)。
- 上下文候选:对账上下文(与计费上下文通过 DailyStat 数据耦合,比对供电局外部数据与内部读数)。
- 事件候选:供电局数据录入(单日/批量)、历史数据重算、异常标记。

## 关联文档
- ARCHITECTURE_ROADMAP.md:对账服务(reconciliation-service)是其 Phase 3 微服务拆分规划中的一员。
- DATABASE_DESIGN.md:本文操作的 electric_meter.db 表(rooms/daily_stats/power_company_daily)即其"现有系统"部分。
- Design_V2.md:routes/reconciliation.py 被其列为水费对账可复用的结构(简化版,仅月度)。
