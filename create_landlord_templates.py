#!/usr/bin/env python3
"""
创建房东管理模板文件
"""

import os

# 创建模板目录
templates_dir = '/mnt/ai-storage/eletric_statistics/templates/landlord'
os.makedirs(templates_dir, exist_ok=True)

# 创建基础模板
base_template = '''{% extends "base.html" %}

{% block title %}{% block landlord_title %}{% endblock %} - 房东管理{% endblock %}

{% block nav_landlord %}active{% endblock %}

{% block content %}
<div class="landlord-container">
    <!-- 侧边栏 -->
    <div class="landlord-sidebar">
        <div class="sidebar-header">
            <h3>🏠 房东管理</h3>
        </div>
        
        <div class="sidebar-menu">
            <a href="{{ url_for('landlord.dashboard') }}" 
               class="sidebar-item {% if request.endpoint == 'landlord.dashboard' %}active{% endif %}">
                📊 仪表板
            </a>
            
            <div class="sidebar-section">租客管理</div>
            <a href="{{ url_for('landlord.tenant_list') }}" 
               class="sidebar-item {% if 'tenant' in request.endpoint %}active{% endif %}">
                👥 租客列表
            </a>
            <a href="{{ url_for('landlord.tenant_create') }}" 
               class="sidebar-item {% if request.endpoint == 'landlord.tenant_create' %}active{% endif %}">
                ➕ 新增租客
            </a>
            
            <div class="sidebar-section">租约管理</div>
            <a href="{{ url_for('landlord.lease_list') }}" 
               class="sidebar-item {% if 'lease' in request.endpoint and 'create' not in request.endpoint %}active{% endif %}">
                📄 租约列表
            </a>
            <a href="{{ url_for('landlord.lease_create') }}" 
               class="sidebar-item {% if request.endpoint == 'landlord.lease_create' %}active{% endif %}">
                ➕ 新增租约
            </a>
            
            <div class="sidebar-section">收支管理</div>
            <a href="{{ url_for('landlord.payment_list') }}" 
               class="sidebar-item {% if 'payment' in request.endpoint %}active{% endif %}">
                💰 租金收取
            </a>
            <a href="{{ url_for('landlord.expense_list') }}" 
               class="sidebar-item {% if 'expense' in request.endpoint %}active{% endif %}">
                📊 支出管理
            </a>
            
            <div class="sidebar-section">其他</div>
            <a href="{{ url_for('landlord.settlement_list') }}" 
               class="sidebar-item {% if 'settlement' in request.endpoint %}active{% endif %}">
                🏦 押金结算
            </a>
            <a href="{{ url_for('landlord.reports') }}" 
               class="sidebar-item {% if 'report' in request.endpoint %}active{% endif %}">
                📈 财务报表
            </a>
        </div>
        
        <div class="sidebar-footer">
            <div class="quick-stats">
                <div class="stat-item">
                    <span>出租率</span>
                    <strong>{{ occupancy_rate }}%</strong>
                </div>
                <div class="stat-item">
                    <span>本月收入</span>
                    <strong>¥{{ monthly_income }}</strong>
                </div>
            </div>
        </div>
    </div>
    
    <!-- 主内容区 -->
    <div class="landlord-content">
        <div class="content-header">
            <h2>{% block landlord_content_title %}{% endblock %}</h2>
            <div class="header-actions">
                {% block landlord_header_actions %}{% endblock %}
            </div>
        </div>
        
        <div class="content-body">
            {% block landlord_content %}{% endblock %}
        </div>
    </div>
</div>
{% endblock %}

{% block styles %}
<style>
.landlord-container {
    display: flex;
    min-height: calc(100vh - 120px);
}

.landlord-sidebar {
    width: 250px;
    background: #f8f9fa;
    border-right: 1px solid #dee2e6;
    display: flex;
    flex-direction: column;
}

.sidebar-header {
    padding: 20px;
    border-bottom: 1px solid #dee2e6;
}

.sidebar-header h3 {
    margin: 0;
    font-size: 1.2rem;
    color: #333;
}

.sidebar-menu {
    flex: 1;
    padding: 10px 0;
}

.sidebar-section {
    padding: 10px 20px;
    font-size: 0.8rem;
    color: #6c757d;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

.sidebar-item {
    display: block;
    padding: 12px 20px;
    color: #495057;
    text-decoration: none;
    transition: all 0.2s;
    border-left: 3px solid transparent;
}

.sidebar-item:hover {
    background: #e9ecef;
    color: #007bff;
    border-left-color: #007bff;
}

.sidebar-item.active {
    background: #e3f2fd;
    color: #007bff;
    border-left-color: #007bff;
    font-weight: 500;
}

.sidebar-footer {
    padding: 20px;
    border-top: 1px solid #dee2e6;
}

.quick-stats {
    background: white;
    border-radius: 8px;
    padding: 15px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.stat-item {
    display: flex;
    justify-content: space-between;
    margin-bottom: 10px;
}

.stat-item:last-child {
    margin-bottom: 0;
}

.stat-item span {
    color: #6c757d;
    font-size: 0.9rem;
}

.stat-item strong {
    color: #333;
    font-size: 1.1rem;
}

.landlord-content {
    flex: 1;
    padding: 20px;
    background: white;
}

.content-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 30px;
    padding-bottom: 15px;
    border-bottom: 1px solid #dee2e6;
}

.content-header h2 {
    margin: 0;
    color: #333;
}

.header-actions {
    display: flex;
    gap: 10px;
}

.content-body {
    min-height: 400px;
}

/* 卡片样式 */
.landlord-card {
    background: white;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
    margin-bottom: 20px;
    overflow: hidden;
}

.card-header {
    padding: 20px;
    background: #f8f9fa;
    border-bottom: 1px solid #dee2e6;
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.card-header h3 {
    margin: 0;
    font-size: 1.1rem;
    color: #333;
}

.card-body {
    padding: 20px;
}

.card-footer {
    padding: 15px 20px;
    background: #f8f9fa;
    border-top: 1px solid #dee2e6;
    text-align: right;
}

/* 表格样式 */
.landlord-table {
    width: 100%;
    border-collapse: collapse;
}

.landlord-table th {
    background: #f8f9fa;
    padding: 12px 15px;
    text-align: left;
    font-weight: 600;
    color: #495057;
    border-bottom: 2px solid #dee2e6;
}

.landlord-table td {
    padding: 12px 15px;
    border-bottom: 1px solid #dee2e6;
    vertical-align: middle;
}

.landlord-table tr:hover {
    background: #f8f9fa;
}

/* 状态标签 */
.status-badge {
    display: inline-block;
    padding: 4px 8px;
    border-radius: 4px;
    font-size: 0.8rem;
    font-weight: 500;
}

.status-active { background: #d4edda; color: #155724; }
.status-terminated { background: #f8d7da; color: #721c24; }
.status-completed { background: #d1ecf1; color: #0c5460; }

.status-paid { background: #d4edda; color: #155724; }
.status-overdue { background: #f8d7da; color: #721c24; }
-status-pending { background: #fff3cd; color: #856404; }

/* 表单样式 */
.landlord-form {
    max-width: 800px;
}

.form-group {
    margin-bottom: 20px;
}

.form-group label {
    display: block;
    margin-bottom: 5px;
    font-weight: 500;
    color: #495057;
}

.form-control {
    width: 100%;
    padding: 8px 12px;
    border: 1px solid #ced4da;
    border-radius: 4px;
    font-size: 1rem;
    transition: border-color 0.15s;
}

.form-control:focus {
    border-color: #80bdff;
    outline: 0;
    box-shadow: 0 0 0 0.2rem rgba(0,123,255,0.25);
}

.form-row {
    display: flex;
    gap: 20px;
    margin-bottom: 20px;
}

.form-row .form-group {
    flex: 1;
    margin-bottom: 0;
}

/* 按钮样式 */
.btn-landlord {
    padding: 8px 16px;
    border: none;
    border-radius: 4px;
    font-size: 0.9rem;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s;
}

.btn-primary {
    background: #007bff;
    color: white;
}

.btn-primary:hover {
    background: #0056b3;
}

.btn-success {
    background: #28a745;
    color: white;
}

.btn-success:hover {
    background: #1e7e34;
}

.btn-danger {
    background: #dc3545;
    color: white;
}

.btn-danger:hover {
    background: #bd2130;
}

.btn-secondary {
    background: #6c757d;
    color: white;
}

.btn-secondary:hover {
    background: #545b62;
}

/* 响应式设计 */
@media (max-width: 768px) {
    .landlord-container {
        flex-direction: column;
    }
    
    .landlord-sidebar {
        width: 100%;
        border-right: none;
        border-bottom: 1px solid #dee2e6;
    }
    
    .sidebar-menu {
        display: flex;
        flex-wrap: wrap;
        gap: 5px;
        padding: 10px;
    }
    
    .sidebar-item {
        flex: 1;
        min-width: 120px;
        text-align: center;
        border-left: none;
        border-bottom: 3px solid transparent;
    }
    
    .sidebar-item.active,
    .sidebar-item:hover {
        border-left: none;
        border-bottom-color: #007bff;
    }
    
    .sidebar-section {
        flex-basis: 100%;
        text-align: center;
    }
}
</style>
{% endblock %}
'''

with open(os.path.join(templates_dir, 'base.html'), 'w') as f:
    f.write(base_template)

# 创建仪表板模板
dashboard_template = '''{% extends "landlord/base.html" %}

{% block landlord_title %}仪表板{% endblock %}
{% block landlord_content_title %}房东管理仪表板{% endblock %}

{% block landlord_content %}
<!-- 关键指标卡片 -->
<div class="metrics-grid">
    <div class="metric-card">
        <div class="metric-icon">🏠</div>
        <div class="metric-content">
            <div class="metric-label">出租率</div>
            <div class="metric-value">{{ occupancy_rate }}%</div>
            <div class="metric-sub">{{ occupied_rooms }}/{{ total_rooms }} 间</div>
        </div>
    </div>
    
    <div class="metric-card metric-income">
        <div class="metric-icon">💰</div>
        <div class="metric-content">
            <div class="metric-label">本月收入</div>
            <div class="metric-value">¥{{ "%.2f"|format(monthly_income) }}</div>
            <div class="metric-sub">租金收入</div>
        </div>
    </div>
    
    <div class="metric-card metric-expense">
        <div class="metric-icon">📊</div>
        <div class="metric-content">
            <div class="metric-label">本月支出</div>
            <div class="metric-value">¥{{ "%.2f"|format(monthly_expense) }}</div>
            <div class="metric-sub">
                公共: ¥{{ "%.2f"|format(public_expense) }}<br>
                维护: ¥{{ "%.2f"|format(maintenance_expense) }}
            </div>
        </div>
    </div>
    
    <div class="metric-card metric-net">
        <div class="metric-icon">💵</div>
        <div class="metric-content">
            <div class="metric-label">本月净收入</div>
            <div class="metric-value">¥{{ "%.2f"|format(monthly_net_income) }}</div>
            <div class="metric-sub">
                {% if monthly_net_income > 0 %}
                <span style="color: #28a745;">盈利</span>
                {% else %}
                <span style="color: #dc3545;">亏损</span>
                {% endif %}
            </div>
        </div>
    </div>
</div>

<!-- 收入趋势图表 -->
<div class="landlord-card">
    <div class="card-header">
        <h3>📈 收入趋势</h3>
        <div class="time-range">
            <a href="?days=7" class="btn-time {% if request.args.get('days', '30') == '7' %}active{% endif %}">7天</a>
            <a href="?days=30" class="btn-time {% if request.args.get('days', '30') == '30' or not request.args.get('days') %}active{% endif %}">30天</a>
            <a href="?days=90" class="btn-time {% if request.args.get('days', '30') == '90' %}active{% endif %}">90天</a>
        </div>
    </div>
    <div class="card-body">
        <canvas id="incomeTrendChart" height="100"></canvas>
    </div>
</div>

<div class="content-row">
    <!-- 即将到期租约 -->
    <div class="content-col">
        <div class="landlord-card">
            <div class="card-header">
                <h3>⏰ 即将到期租约</h3>
                <a href="{{ url_for('landlord.lease_list') }}" class="btn-link">查看全部</a>
            </div>
            <div class="card-body">
                {% if expiring_leases %}
                <table class="landlord-table compact">
                    <thead>
                        <tr>
                            <th>房间</th>
                            <th>租客</th>
                            <th>到期日</th>
                            <th>剩余天数</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for lease in expiring_leases %}
                        <tr>
                            <td>{{ lease.room.name }}</td>
                            <td>{{ lease.tenant.name }}</td>
                            <td>{{ lease.end_date }}</td>
                            <td>
                                <span class="days-badge {% if lease.days_remaining <= 7 %}danger{% elif lease.days_remaining <= 30 %}warning{% else %}normal{% endif %}">
                                    {{ lease.days_remaining }} 天
                                </span>
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
                {% else %}
                <div class="empty-state">
                    <div class="empty-icon">🎉</div>
                    <p>暂无即将到期的租约</p>
                </div>
                {% endif %}
            </div>
        </div>
    </div>
    
    <!-- 逾期未付租金 -->
    <div class="content-col">
        <div class="landlord-card">
            <div class="card-header">
                <h3>⚠️ 逾期未付租金</h3>
                <a href="{{ url_for('landlord.payment_list') }}" class="btn-link">查看全部</a>
            </div>
            <div class="card-body">
                {% if overdue_payments %}
                <table class="landlord-table compact">
                    <thead>
                        <tr>
                            <th>房间</th>
                            <th>租客</th>
                            <th>逾期金额</th>
                            <th>逾期天数</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for payment in overdue_payments %}
                        <tr>
                            <td>{{ payment.room.name }}</td>
                            <td>{{ payment.tenant.name }}</td>
                            <td class="amount">¥{{ "%.2f"|format(payment.total_due) }}</td>
                            <td>
                                <span class="overdue-badge">
                                    {{ payment.overdue_days }} 天
                                </span>
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
                {% else %}
                <div class="empty-state">
                    <div class="empty-icon">✅</div>
                    <p>暂无逾期未付租金</p>
                </div>
                {% endif %}
            </div>
        </div>
    </div>
</div>

<!-- 支出分类统计 -->
<div class="landlord-card">
    <div class="card-header">
        <h3>📋 本月支出分类</h3>
    </div>
    <div class="card-body">
        {% if expense_by_category %}
        <div class="expense-categories">
            {% for item in expense_by_category %}
            <div class="category-item">
                <div class="category-header">
                    <span class="category-name">{{ item.category }}</span>
                    <span class="category-amount">¥{{ "%.2f"|format(item.amount) }}</span>
                </div>
                <div class="category-bar">
                    {% set max_amount = expense_by_category|map(attribute='amount')|max %}
                    {% set width = (item.amount / max_amount * 100) if max_amount > 0 else 0 %}
                    <div class="bar-fill" style="width: {{ width }}%; background: {% if item.type == 'public' %}#3498db{% elif item.type == 'maintenance' %}#e74c3c{% elif item.type == 'fixed' %}#2ecc71{% else %}#9b59b6{% endif %};"></div>
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <div class="empty-state">
            <div class="empty-icon">📊</div>
            <p>本月暂无支出记录</p>
        </div>
        {% endif %}
    </div>
</div>
{% endblock %}

{% block scripts %}
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
// 收入趋势图表
document.addEventListener('DOMContentLoaded', function() {
    const ctx = document.getElementById('incomeTrendChart');
    if (!ctx) return;
    
    // 获取趋势数据
    const days = new URLSearchParams(window.location.search).get('days') || 30;
    fetch(`{{ url_for('landlord.api_income_trend') }}?days=${days}`)
        .then(response => response.json())
        .then(data => {
            const dates = data.map(item => item.date);
            const incomes = data.map(item => item.income);
            
            new Chart(ctx, {
                type: 'line',
                data: {
                    labels: dates,
                    datasets: [{
                        label: '日收入',
                        data: incomes,
                        borderColor: '#28a745',
                        backgroundColor: 'rgba(40, 167, 69, 0.1)',
                        tension: 0.4,
                        fill: true
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: false
                        }
                    },
                    scales: {
                        x: {
                            grid: {
                                display: false
                            }
                        },
                        y: {
                            beginAtZero: true,
                            ticks: {
                                callback: function(value) {
                                    return '¥' + value;
                                }
                            }
                        }
                    }
                }
            });
        });
});

// 自动刷新数据
setInterval(function() {
    // 可以添加自动刷新逻辑
}, 300000); // 5分钟刷新一次
</script>

<style>
.metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 20px;
    margin-bottom: 30px;
}

.metric-card {
    background: white;
    border-radius: 10px;
    padding: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
    display: flex;
    align-items: center;
    gap: 15px;
}

.metric-icon {
    font-size: 2rem;
}

.metric-content {
    flex: 1;
}

.metric-label {
    font-size: 0.9rem;
    color: #6c757d;
    margin-bottom: 5px;
}

.metric-value {
    font-size: 1.8rem;
    font-weight: 600;
    color: #333;
    line-height: 1;
    margin-bottom: 5px;
}

.metric-sub {
    font-size: 0.8rem;
    color: #6c757d;
}

.metric-income .metric-value { color: #28a745; }
.metric-expense .metric-value { color: #e74c3c; }
.metric-net .metric-value { color: #007bff; }

.content-row {
    display: flex;
    gap: 20px;
    margin-bottom: 20px;
}

@media (max-width: 768px) {
    .content-row {
        flex-direction: column;
    }
}

.content-col {
    flex: 1;
}

.landlord-table.compact th,
.landlord-table.compact td {
    padding: 8px 12px;
    font-size: 0.9rem;
}

.days-badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 12px;
    font-size: 0.8rem;
    font-weight: 500;
}

.days-badge.normal { background: #d4edda; color: #155724; }
.days-badge.warning { background: #fff3cd; color: #856404; }
.days-badge.danger { background: #f8d7da; color: #721c24; }

.overdue-badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 12px;
    background: #f8d7da;
    color: #721c24;
    font-size: 0.8rem;
    font-weight: 500;
}

.empty-state {
    text-align: center;
    padding: 40px 20px;
    color: #6c757d;
}

.empty-icon {
    font-size: 3rem;
    margin-bottom: 10px;
    opacity: 0.5;
}

.expense-categories {
    max-width: 600px;
    margin: 0 auto;
}

.category-item {
    margin-bottom: 15px;
}

.category-header {
    display: flex;
    justify-content: space-between;
    margin-bottom: 5px;
}

.category-name {
    font-weight: 500;
    color: #333;
}

.category-amount {
    font-weight: 600;
    color: #333;
}

.category-bar {
    height: 8px;
    background: #e9ecef;
    border-radius: 4px;
    overflow: hidden;
}

.bar-fill {
    height: 100%;
    border-radius: 4px;
    transition: width 0.5s ease;
}

.time-range {
    display: flex;
    gap: 5px;
}

.btn-time {
    padding: 4px 12px;
    border: 1px solid #dee2e6;
    border-radius: 4px;
    background: white;
    color: #495057;
    text-decoration: none;
    font-size: 0.8rem;
    transition: all 0.2s;
}

.btn-time:hover {
    border-color: #007bff;
    color: #007bff;
}

.btn-time.active {
    background: #007bff;
    border-color: #007bff;
    color: white;
}

.btn-link {
    font-size: 0.9rem;
    color: #007bff;
    text-decoration: none;
}

.btn-link:hover {
    text-decoration: underline;
}

.amount {
    font-family: 'Courier New', monospace;
    font-weight: 600;
}
</style>
{% endblock %}
'''

with open(os.path.join(templates_dir, 'dashboard.html'), 'w') as f:
    f.write(dashboard_template)

# 创建租客列表模板
tenants_template = '''{% extends "landlord/base.html" %}

{% block landlord_title %}租客管理{% endblock %}
{% block landlord_content_title %}租客列表{% endblock %}

{% block landlord_header_actions %}
<a href="{{ url_for('landlord.tenant_create') }}" class="btn-landlord btn-primary">
    ➕ 新增租客
</a>
{% endblock %}

{% block landlord_content %}
<!-- 搜索栏 -->
<div class="landlord-card">
    <div class="card-body">
        <form method="get" class="search-form">
            <div class="form-row">
                <div class="form-group" style="flex: 2;">
                    <input type="text" 
                           name="search" 
                           value="{{ search }}"
                           placeholder="搜索租客姓名、电话、身份证号..."
                           class="form-control">
                </div>
                <div class="form-group">
                    <button type="submit" class="btn-landlord btn-primary">
                        🔍 搜索
                    </button>
                    {% if search %}
                    <a href="{{ url_for('landlord.tenant_list') }}" class="btn-landlord btn-secondary">
                        重置
                    </a>
                    {% endif %}
                </div>
            </div>
        </form>
    </div>
</div>

<!-- 租客列表 -->
<div class="landlord-card">
    <div class="card-body">
        {% if tenants.items %}
        <table class="landlord-table">
            <thead>
                <tr>
                    <th>姓名</th>
                    <th>电话</th>
                    <th>身份证号</th>
                    <th>微信号</th>
                    <th>紧急联系人</th>
                    <th>创建时间</th>
                    <th>操作</th>
                </tr>
            </thead>
            <tbody>
                {% for tenant in tenants.items %}
                <tr>
                    <td>
                        <a href="{{ url_for('landlord.tenant_detail', tenant_id=tenant.id) }}" 
                           class="tenant-link">
                            {{ tenant.name }}
                        </a>
                    </td>
                    <td>{{ tenant.phone }}</td>
                    <td>{{ tenant.id_number or '—' }}</td>
                    <td>{{ tenant.wechat or '—' }}</td>
                    <td>
                        {% if tenant.emergency_contact %}
                        {{ tenant.emergency_contact }}<br>
                        <small>{{ tenant.emergency_phone or '' }}</small>
                        {% else %}
                        —
                        {% endif %}
                    </td>
                    <td>{{ tenant.created_at.strftime('%Y-%m-%d') }}</td>
                    <td>
                        <div class="action-buttons">
                            <a href="{{ url_for('landlord.tenant_detail', tenant_id=tenant.id) }}" 
                               class="btn-action btn-view" title="查看">
                                👁️
                            </a>
                            <a href="{{ url_for('landlord.tenant_edit', tenant_id=tenant.id) }}" 
                               class="btn-action btn-edit" title="编辑">
                                ✏️
                            </a>
                            <form method="post" 
                                  action="{{ url_for('landlord.tenant_delete', tenant_id=tenant.id) }}"
                                  class="delete-form"
                                  onsubmit="return confirm('确定要删除租客 {{ tenant.name }} 吗？');">
                                <button type="submit" class="btn-action btn-delete" title="删除">
                                    🗑️
                                </button>
                            </form>
                        </div>
                    </td>
                </tr>
                {% endfor %}
            </tbody>
        </table>

        <!-- 分页 -->
        {% if tenants.pages > 1 %}
        <div class="pagination">
            {% if tenants.has_prev %}
            <a href="{{ url_for('landlord.tenant_list', page=tenants.prev_num, search=search) }}" 
               class="page-link">上一页</a>
            {% endif %}

            {% for page_num in tenants.iter_pages(left_edge=2, left_current=2, right_current=3, right_edge=2) %}
                {% if page_num %}
                    {% if page_num == tenants.page %}
                    <span class="page-link active">{{ page_num }}</span>
                    {% else %}
                    <a href="{{ url_for('landlord.tenant_list', page=page_num, search=search) }}" 
                       class="page-link">{{ page_num }}</a>
                    {% endif %}
                {% else %}
                    <span class="page-link disabled">...</span>
                {% endif %}
            {% endfor %}

            {% if tenants.has_next %}
            <a href="{{ url_for('landlord.tenant_list', page=tenants.next_num, search=search) }}" 
               class="page-link">下一页</a>
            {% endif %}
        </div>
        {% endif %}
        
        <div class="summary">
            共 {{ tenants.total }} 位租客，显示 {{ tenants.items|length }} 位
        </div>
        
        {% else %}
        <div class="empty-state">
            <div class="empty-icon">👥</div>
            <p>{% if search %}未找到匹配的租客{% else %}暂无租客记录{% endif %}</p>
            {% if not search %}
            <a href="{{ url_for('landlord.tenant_create') }}" class="btn-landlord btn-primary">
                ➕ 添加第一个租客
            </a>
            {% endif %}
        </div>
        {% endif %}
    </div>
</div>
{% endblock %}

{% block styles %}
{{ super() }}
<style>
.search-form {
    margin-bottom: 0;
}

.tenant-link {
    color: #007bff;
    text-decoration: none;
    font-weight: 500;
}

.tenant-link:hover {
    text-decoration: underline;
}

.action-buttons {
    display: flex;
    gap: 5px;
}

.btn-action {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    border: none;
    border-radius: 4px;
    background: none;
    cursor: pointer;
    font-size: 1rem;
    transition: all 0.2s;
}

.btn-view:hover { background: #e3f2fd; color: #007bff; }
.btn-edit:hover { background: #fff3cd; color: #856404; }
.btn-delete:hover { background: #f8d7da; color: #721c24; }

.delete-form {
    display: inline;
}

.pagination {
    display: flex;
    justify-content: center;
    gap: 5px;
    margin-top: 20px;
}

.page-link {
    display: inline-block;
    padding: 6px 12px;
    border: 1px solid #dee2e6;
    border-radius: 4px;
    color: #007bff;
    text-decoration: none;
}

.page-link:hover {
    background: #e9ecef;
    border-color: #dee2e6;
}

.page-link.active {
    background: #007bff;
    border-color: #007bff;
    color: white;
}

.page-link.disabled {
    color: #6c757d;
    cursor: not-allowed;
}

.summary {
    text-align: center;
    margin-top: 15px;
    color: #6c757d;
    font-size: 0.9rem;
}
</style>
{% endblock %}
'''

with open(os.path.join(templates_dir, 'tenants.html'), 'w') as f:
    f.write(tenants_template)

print("✅ 房东管理模板创建完成")
print("📁 创建的文件:")
print(f"  - {templates_dir}/base.html")
print(f"  - {templates_dir}/dashboard.html")
print(f"  - {templates_dir}/tenants.html")
print("\n⚠️ 需要继续创建: tenant_form.html, tenant_detail.html, leases.html, lease_form.html, lease_detail.html 等")