# 自建房分户用电管理系统 - UI重构包

## 文件清单

| 文件名 | 用途 | 覆盖路径 |
|--------|------|----------|
| base.html | 全局基础模板 | templates/base.html |
| index.html | 首页/管控台 | templates/index.html |
| room_detail.html | 房间详情页（核心修正） | templates/room_detail.html |
| reconciliation.html | 供电局对账中心 | templates/reconciliation.html |
| bill_daily.html | 录入供电局度数 | templates/bill_daily.html |
| room.py | 房间路由（后端适配） | routes/room.py |

## 核心功能修正

### 去掉日总累计估算，保留跨期实际用电

**修改前问题：**
- 同时展示"区间总用电"和"跨期实际用电"，用户不知道该信哪个
- 对漏抄天进行平均估算，数据不真实
- 表格中显示估算的日数据，误导用户

**修改后方案：**
- 只保留"跨期实际用电"作为唯一核心数据
- 没抄就是没抄，不编造估算值
- 数据缺失时明确提示"数据缺失"
- 新增"抄表覆盖率"指标，帮助改善抄表习惯

## 安装步骤

1. 备份原文件
2. 将本包中的文件覆盖到对应路径
3. 如果 static/css/style.css 有冲突，建议清理或注释全局样式
4. 重启 Flask 服务

## 设计亮点

- 16px 统一圆角、柔和阴影
- 渐变色卡片区分数据类型
- 状态徽章和颜色编码
- 响应式适配手机/平板/桌面
- 打印优化（隐藏导航和按钮）
