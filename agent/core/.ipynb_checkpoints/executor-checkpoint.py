# agent/core/executor.py
"""
工具执行器
"""

from agent.tools.registry import TOOL_FUNCTIONS

class ToolExecutor:
    @staticmethod
    def execute(tool_name, **kwargs):
        """执行工具函数，自动适配单房间/多房间参数"""
        
        # ===== 新增：多房间参数自动转换 =====
        # 如果调用 get_room_bills 但传入了 room_names，自动切换到 get_room_bills_batch
        if tool_name == 'get_room_bills':
            if 'room_names' in kwargs and isinstance(kwargs['room_names'], list):
                # 有多房间参数，切换到批量工具
                from agent.tools.db_tools import get_room_bills_batch
                return get_room_bills_batch(**kwargs)
            elif 'room_name' in kwargs and ',' in str(kwargs['room_name']):
                # 单个房间名字符串中包含逗号，说明是多个房间
                names = [n.strip() for n in kwargs['room_name'].split(',')]
                from agent.tools.db_tools import get_room_bills_batch
                return get_room_bills_batch(room_names=names, month=kwargs.get('month'))
        
        # 正常执行
        func = TOOL_FUNCTIONS.get(tool_name)
        if not func:
            return {"error": f"未知工具: {tool_name}"}
        try:
            return func(**kwargs)
        except TypeError as e:
            # 如果参数不匹配，尝试自适应处理
            if 'room_names' in str(e) and tool_name == 'get_room_bills':
                from agent.tools.db_tools import get_room_bills_batch
                return get_room_bills_batch(**kwargs)
            return {"error": str(e)}
        except Exception as e:
            return {"error": str(e)}