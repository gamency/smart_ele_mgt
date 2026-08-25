# routes/agent_admin.py
from flask import Blueprint, render_template, request, jsonify
from models import db, ChatSession, SystemConfig
from agent.prompt_manager import PromptManager
from agent.tools.registry import TOOLS, TOOL_FUNCTIONS
from utils.llm_client import get_llm_config_from_db
from datetime import datetime

bp = Blueprint('agent_admin', __name__, url_prefix='/agent-admin')


@bp.route('/')
def index():
    """Agent 管理主页面"""
    return render_template('agent_admin/index.html')


@bp.route('/api/stats')
def api_stats():
    """获取概览统计数据"""
    pm = PromptManager()
    
    # 统计 Prompt 数量
    personas = len(pm.list_personas())
    sections = len(pm.list_sections())
    templates = len(pm.list_templates())
    
    # 统计工具
    tools_total = len(TOOLS)
    tools_registered = len(TOOL_FUNCTIONS)
    
    # 统计会话
    sessions_total = ChatSession.query.count()
    sessions_active = ChatSession.query.filter(
        ChatSession.updated_at >= datetime.now().replace(year=datetime.now().year-1)
    ).count()
    
    # LLM 状态
    llm_config = get_llm_config_from_db()
    llm_status = '已配置' if llm_config.get('api_key') else '未配置'
    
    return jsonify({
        'llm_status': llm_status,
        'prompts_total': personas + sections + templates,
        'tools_total': tools_total,
        'tools_registered': tools_registered,
        'sessions_total': sessions_total,
        'sessions_active': sessions_active,
        'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M')
    })

# routes/agent_admin.py - 在文件末尾添加

@bp.route('/api/tools')
def api_tools():
    """获取工具列表及注册状态"""
    tools = []
    registered_names = set(TOOL_FUNCTIONS.keys())
    for tool in TOOLS:
        tools.append({
            'name': tool.get('name'),
            'description': tool.get('description', ''),
            'parameters': tool.get('parameters', []),
            'category': tool.get('category', '通用'),
            'usage': tool.get('usage', '通用'),
        })
    return jsonify({
        'tools': tools,
        'registered_functions': list(registered_names)
    })