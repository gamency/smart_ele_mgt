# agent/tools/registry.py
"""
工具注册表
"""

from agent.tools.db_tools import (
    get_room_bills,
    get_room_tenancy,
    get_room_usage,
    get_overdue_rooms,
    get_overview_stats,
    get_public_usage,
    get_repair_records,
    get_room_bills_batch,
    get_all_room_rents,
)

# 工具描述（用于意图识别）
TOOLS = [
    {
        "name": "get_room_bills",
        "description": "查询指定房间在指定月份的账单，返回应收金额、已收金额、余额和状态",
        "parameters": ["room_name", "month"]
    },
    {
        "name": "get_room_tenancy", 
        "description": "查询指定房间的租约信息，包括租客、月租金、租期、押金",
        "parameters": ["room_name"]
    },
    {
        "name": "get_room_usage",
        "description": "查询指定房间在指定月份的水电用量",
        "parameters": ["room_name", "month"]
    },
    {
        "name": "get_overdue_rooms",
        "description": "查询所有逾期未缴账单的房间列表",
        "parameters": []
    },
    {
        "name": "get_overview_stats",
        "description": "获取整栋楼的整体统计数据，包括总应收、总实收、逾期账单数、出租率",
        "parameters": ["month"]
    },
    {
        "name": "get_public_usage",
        "description": "查询公共用电的用量和费用",
        "parameters": ["month"]
    },
    {
        "name": "get_repair_records",
        "description": "查询设备维修记录",
        "parameters": ["device_type"]
    },
    {
        "name": "get_room_bills_batch",
        "description": "批量查询多个房间的账单，返回汇总数据。当用户询问多个房间的账单汇总时使用。",
        "parameters": ["room_names", "month"]
    },
    {
        "name": "get_all_room_rents",
        "description": "获取所有分户出租房间的月租金，可排除指定房间。当用户问'除去XX房间，剩余房间的房租'时使用",
        "parameters": ["exclude_rooms"]
    },
]

# 工具函数映射
TOOL_FUNCTIONS = {
    "get_room_bills": get_room_bills,
    "get_room_tenancy": get_room_tenancy,
    "get_room_usage": get_room_usage,
    "get_overdue_rooms": get_overdue_rooms,
    "get_overview_stats": get_overview_stats,
    "get_public_usage": get_public_usage,
    "get_repair_records": get_repair_records,
    "get_room_bills_batch": get_room_bills_batch,
    "get_all_room_rents": get_all_room_rents,
}