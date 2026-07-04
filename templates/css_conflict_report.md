
# 🔴 CSS 冲突分析报告

## 一、冲突总览

| 文件 | 内嵌选择器数 | 与 style.css 冲突数 |
|------|-------------|-------------------|
| base(1).html | 23 | 13 |
| index(1).html | 82 | 32 |
| room_detail(1).html | 64 | 24 |
| reconciliation(1).html | 61 | 20 |
| bill_daily(1).html | 32 | 12 |
| **总计** | **262** | **101** |

---

## 二、冲突分类

### 🔴 严重冲突（视觉效果被覆盖）

#### 1. `.card` - 圆角和阴影不一致
- **style.css**: `border-radius: 10px`, `box-shadow: 0 2px 8px rgba(0,0,0,0.06)`
- **所有HTML**: `border-radius: 16px`, `box-shadow: 0 1px 3px rgba(0,0,0,0.04)`, 多了 `border: 1px solid #e8ecf1`
- **结果**: HTML 内嵌样式优先级更高，style.css 的卡片样式被完全覆盖

#### 2. `.navbar` - 背景色不同
- **style.css**: `background: #1a237e` (纯深蓝)
- **base.html**: `background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%)` (渐变)
- **结果**: 实际显示的是渐变背景，style.css 的纯蓝色被覆盖

#### 3. `.stats-grid` - 列数定义冲突
- **style.css**: `grid-template-columns: repeat(auto-fit, minmax(240px, 1fr))` (自动适配)
- **index.html**: 无列定义，依赖 `.stats-grid-3` 子类
- **room_detail.html**: `grid-template-columns: repeat(4, 1fr)` (固定4列)
- **reconciliation.html**: `grid-template-columns: repeat(4, 1fr)` (固定4列)
- **结果**: 各页面列数由各自定义决定，style.css 的自动适配只在未覆盖的页面生效

#### 4. `.data-table` - 边框模型冲突
- **style.css**: `border-collapse: collapse` (合并边框)
- **所有HTML**: `border-collapse: separate; border-spacing: 0` (分离边框)
- **结果**: 分离边框模型生效，但表头/单元格的 border-bottom 仍然显示

#### 5. `.stat-card` - 样式完全不同
- **style.css**: 基础白底卡片
- **index.html**: 渐变背景卡片（蓝/绿/红/橙/灰）
- **room_detail.html**: 顶部彩色条卡片（primary/success/warning/info/danger/muted）
- **结果**: style.css 的 `.stat-card` 几乎从未生效，被完全覆盖

---

### 🟡 中等冲突（部分属性被覆盖）

#### 6. `.view-tabs`
- **style.css**: 白色背景，蓝色 active
- **room_detail.html**: 灰色背景 `#f3f4f6`，圆角更大
- **结果**: room_detail 页面显示灰色标签，其他页面如果未覆盖则显示白色

#### 7. `.btn` / `.btn-primary`
- **style.css**: `.btn-primary { background: #1565c0 }`
- **各HTML**: `.btn-primary { background: #4a6cf7 }` (更亮的蓝)
- **结果**: 各页面按钮颜色更亮

#### 8. `.page-header h1`
- **style.css**: `color: #1a237e` (深蓝)
- **各HTML**: `color: #1a1a2e` (近黑)
- **结果**: 标题颜色更暗

---

### 🟢 轻微冲突（基本一致）

#### 9. `.date-filter`, `.filter-form`, `.export-btns`
- 结构和功能基本一致，只有微小差异（padding、gap 值不同）

#### 10. `.chart-legend`, `.legend-item`
- 基本一致，HTML 中增加了 `flex-wrap: wrap`

---

## 三、根本原因

### 问题1: style.css 已过时
style.css 是最初版本的基础样式，但后续开发中：
- 每个页面都添加了更精致的 `<style>` 块
- 这些内嵌样式选择器与 style.css 大量重复
- 由于 **内嵌样式优先级高于外部样式表**，style.css 实际上被架空

### 问题2: 没有统一的 CSS 变量系统
- style.css 使用 `#1a237e`、`#1565c0` 等硬编码颜色
- HTML 内嵌样式使用 `#4a6cf7`、`#1a1a2e` 等不同颜色
- 导致同一系统出现多种蓝色、多种灰色

### 问题3: 响应式断点不统一
- style.css: `@media (max-width: 768px)`
- index.html: `@media (max-width: 900px)`
- room_detail.html: `@media (max-width: 1024px)` 和 `@media (max-width: 640px)`
- 不同页面在不同宽度下切换布局，体验不一致

---

## 四、解决方案

### 方案A: 以 HTML 内嵌样式为准，删除 style.css 中冲突部分（推荐）

**优点**: 改动最小，保留当前视觉效果
**缺点**: 每个页面仍有大量重复 CSS

**操作步骤**:
1. 删除 style.css 中所有与 HTML 冲突的选择器（约 70 个）
2. 保留 style.css 中仅在 HTML 中未定义的选择器（约 60 个）
3. 这些保留的选择器包括：
   - `.entry-table*` (抄表录入页)
   - `.setup-box*` (初始化向导)
   - `.form-actions*` (表单操作)
   - `.option-card*` (选项卡片)
   - `.floor-config*` (楼层配置)
   - `.template-preview*` (模板预览)
   - `.cross-row` / `.summary-row` (汇总行)
   - `.type-商铺` / `.type-房东自住` / `.type-空置`

### 方案B: 统一提取到 style.css，删除所有 HTML 内嵌样式（长期维护推荐）

**优点**: 样式集中管理，无重复，易于维护
**缺点**: 工作量大，需要仔细测试每个页面

**操作步骤**:
1. 以最新的 HTML 内嵌样式为基准
2. 合并所有选择器到 style.css
3. 删除所有 HTML 中的 `<style>` 块
4. 使用 CSS 变量统一颜色系统
5. 统一响应式断点

### 方案C: 折中方案 - 提取公共组件样式到 style.css，保留页面特有样式在 HTML 中

**这是最佳实践**，具体操作：

**保留在 style.css 中（全局公共组件）**:
```css
/* 基础 */
body, .container, .navbar, .nav-links, .nav-brand
/* 按钮 */
.btn, .btn-primary, .btn-export, .btn-print
/* 卡片基础 */
.card, .card h3
/* 表格基础 */
.data-table, .data-table th, .data-table td
/* 表单 */
.filter-form, .date-filter
/* 提示 */
.alert, .alert-success, .alert-danger, .alert-warning
```

**保留在 HTML 中（页面特有）**:
```css
/* index.html */
.stats-grid-3, .stat-card 的渐变变体, .recon-summary-bar
/* room_detail.html */
.view-tabs 的 pill 样式, .stat-card::before 顶部条
/* reconciliation.html */
.modal 弹窗样式, .threshold-config
/* bill_daily.html */
.bill-compare, .compare-item
```

---

## 五、具体修复建议（立即可执行）

### 1. 删除 style.css 中以下完全冲突的选择器

这些选择器在 HTML 中有更完善的定义，保留 style.css 中的只会造成混乱：

```css
/* 删除 - 与 base.html 冲突 */
.navbar, .nav-brand, .nav-links, .nav-links a, .nav-links a:hover

/* 删除 - 与所有 HTML 冲突 */
.card, .card h3
.stats-grid, .stat-card, .stat-card:hover, .stat-label, .stat-value, .stat-value small, .stat-sub
.data-table, .data-table th, .data-table td, .data-table tr:hover
.date-filter, .filter-form, .filter-form select, .filter-form input
.page-header, .page-header h1
.view-tabs, .view-tabs .tab, .view-tabs .tab.active, .view-tabs .tab:hover
.room-meta, .room-search, .room-search input
.room-link, .room-link:hover, .room-name, .room-kwh
.floor-groups, .floor-header, .floor-header:hover, .floor-rooms
.chart-legend, .legend-item, .legend-item .dot
.chart-note
.alert-card, .alert-list, .alert-item, .alert-item a
.text-danger, .text-success
.type-分户出租, .type-公共用电
.bill-compare, .compare-item, .compare-item span, .compare-item strong
.compare-item.danger, .compare-item.success, .compare-item.warning
.export-btns
.btn-print, .btn-print:hover
```

### 2. 保留在 style.css 中的选择器（未在 HTML 中定义）

```css
/* 保留 - 抄表录入页专用 */
.entry-controls, .entry-table, .entry-table th, .entry-table td
.entry-table input, .entry-table input:focus, .entry-table input.has-value
.entry-table tr.status-complete, .entry-table tr.status-partial, .entry-table tr.status-missing
.form-actions, .form-actions .hint

/* 保留 - 初始化向导专用 */
.setup-box, .setup-box h2, .setup-box p, .setup-box label
.setup-box input, .setup-box select, .setup-box .btn
.option-group, .option-card, .option-card:hover, .option-card input
.option-card:has(input:checked), .option-title, .option-desc
.template-preview, .floor-preview, .room-tags, .room-tag
.floor-config, .floor-config h4, .room-input, .room-input input, .room-input select

/* 保留 - 汇总行 */
.cross-row, .cross-row td, .summary-row, .summary-row td

/* 保留 - 其他类型标签 */
.type-商铺, .type-房东自住, .type-空置

/* 保留 - 高亮卡片 */
.stat-card.highlight, .stat-card.highlight .stat-sub, .stat-card.highlight .stat-value
.stat-card.highlight-cost, .stat-card.highlight-cost .stat-sub, .stat-card.highlight-cost .stat-value

/* 保留 - 打印和响应式 */
@media print { ... }
@media (max-width: 768px) { ... }
```

### 3. 新增统一 CSS 变量到 base.html

在 base.html 的 `<style>` 中添加：

```css
:root {
    --primary: #4a6cf7;
    --primary-dark: #3d5ce0;
    --success: #10b981;
    --warning: #f59e0b;
    --danger: #ef4444;
    --text-primary: #1a1a2e;
    --text-secondary: #6b7280;
    --text-muted: #9ca3af;
    --bg-body: #f5f7fa;
    --bg-card: #ffffff;
    --border-color: #e8ecf1;
    --shadow-sm: 0 1px 3px rgba(0,0,0,0.04);
    --shadow-md: 0 4px 16px rgba(0,0,0,0.08);
    --radius-sm: 8px;
    --radius-md: 12px;
    --radius-lg: 16px;
}
```

---

## 六、对图表问题的影响

图表变长和消失的问题**与 CSS 冲突无直接关系**，但 style.css 中的以下规则可能间接影响：

```css
/* style.css 中 */
.container { max-width: 1400px; margin: 20px auto; padding: 0 20px; }

/* base.html 中 */
.container { max-width: 1400px; margin: 0 auto; padding: 24px 32px 40px; }
```

这个冲突很小，但 base.html 的 `padding: 24px 32px` 比 style.css 的 `padding: 0 20px` 更合理。

**图表问题的真正原因**（已在之前的修复中解决）：
1. Chart.js 4.x `canvas height="80"` 不按像素工作
2. 需要 `maintainAspectRatio: false` + CSS 容器高度
3. 楼层图表数据可能为 null
