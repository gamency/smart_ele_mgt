"""
房东管理路由模块
"""

from flask import Blueprint

bp = Blueprint('landlord', __name__, url_prefix='/landlord')

# 导入路由
from . import tenants, leases, payments, expenses, dashboard, settlements
