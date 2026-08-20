# agent/core/executor.py
"""
工具执行器
"""

from agent.tools.registry import TOOL_FUNCTIONS


class ToolExecutor:
    @staticmethod
    def execute(tool_name, **kwargs):
        """执行工具函数"""
        func = TOOL_FUNCTIONS.get(tool_name)
        if not func:
            return {"error": f"未知工具: {tool_name}"}
        try:
            return func(**kwargs)
        except Exception as e:
            return {"error": str(e)}