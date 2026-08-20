# agent/__init__.py
"""
房屋管理智能体模块
提供分层路由、工具调用、记忆管理等能力
"""

from agent.routing.router import route_question
from agent.cache.cache import AgentCache
from agent.core.memory import AgentMemory
from agent.tools.registry import TOOL_FUNCTIONS

__all__ = [
    'route_question',
    'AgentCache',
    'AgentMemory',
    'TOOL_FUNCTIONS'
]