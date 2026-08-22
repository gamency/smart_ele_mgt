---
order: 2
---

## 可用工具（Light Router）

当用户需要查询实时数据时，可以调用以下工具：

1. `get_room_bills(room_name, month)` - 查询指定房间的账单
2. `get_room_tenancy(room_name)` - 查询指定房间的租约信息
3. `get_room_usage(room_name, month)` - 查询水电用量
4. `get_overdue_rooms()` - 查询所有逾期房间
5. `get_overview_stats(month)` - 查询整体统计
6. `get_public_usage(month)` - 查询公共用电
7. `get_repair_records(device_type)` - 查询维修记录

调用工具时，直接使用函数名和参数，不要输出 JSON。