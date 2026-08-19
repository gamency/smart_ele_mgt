# routes/assistant.py

TOOLS = [
    {
        "name": "get_room_bills",
        "description": "查询指定房间在指定月份的账单，返回金额和状态",
        "parameters": {
            "room_name": "房间名称，如'205'",
            "month": "月份，格式YYYY-MM，默认当前月份"
        }
    },
    {
        "name": "get_room_usage",
        "description": "查询指定房间在指定月份的用量",
        "parameters": {
            "room_name": "房间名称",
            "month": "月份，格式YYYY-MM"
        }
    },
    {
        "name": "get_overdue_rooms",
        "description": "查询所有逾期未缴账单的房间列表",
        "parameters": {}
    },
    {
        "name": "get_room_tenancy",
        "description": "查询指定房间的租约信息",
        "parameters": {
            "room_name": "房间名称"
        }
    }
]