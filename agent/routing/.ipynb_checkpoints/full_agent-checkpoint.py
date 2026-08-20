# agent/routing/full_agent.py
"""
第3层：完整 ReAct Agent（仅复杂问题触发）
"""

import re
import json
from datetime import datetime
from utils.llm_client import call_llm
from agent.tools.registry import TOOL_FUNCTIONS
from agent.core.executor import ToolExecutor
from agent.routing.light_router import LightRouter


class FullAgent:
    @staticmethod
    def run(question, context=None, max_iterations=5):
        """运行完整 Agent"""
        if context is None:
            context = {}
        
        memory = []
        
        system_prompt = """
你是一个房屋管理助手智能体。你需要通过推理和使用工具来回答用户的问题。

可用工具：
1. read_wiki(room_name) - 读取房间的知识库页面
2. query_bills(room_name, month) - 查询房间账单
3. query_usage(room_name, month) - 查询水电用量
4. query_overdue() - 查询逾期房间
5. query_overview(month) - 查询整体统计
6. query_public(month) - 查询公共用电
7. search_repair(device) - 查询维修记录

规则：
- 一次只调用一个工具
- 观察结果后决定下一步
- 如果信息足够，直接回答用户

输出格式：
Thought: [分析当前情况]
Action: [工具名]
Action Input: [工具参数]

或者：
Thought: [分析结论]
Answer: [最终回答]
"""
        
        for i in range(max_iterations):
            # 构建 prompt（不用 f-string，用拼接）
            parts = []
            parts.append(system_prompt)
            parts.append("")
            if context:
                parts.append(f"当前上下文：房间={context.get('room_name')}, 月份={context.get('month')}")
            parts.append("")
            if memory:
                parts.append("对话历史：")
                parts.extend(memory[-5:])
            parts.append("")
            parts.append(f"用户问题：{question}")
            parts.append("")
            parts.append("请思考并决定下一步：")
            
            prompt = "\n".join(parts)
            
            try:
                response = call_llm([
                    {"role": "user", "content": prompt}
                ], temperature=0.2)
            except Exception as e:
                return f"Agent 思考失败：{str(e)}"
            
            if 'Answer:' in response:
                answer = response.split('Answer:')[-1].strip()
                return answer
            
            if 'Action:' in response and 'Action Input:' in response:
                action_match = re.search(r'Action:\s*(.+)', response)
                input_match = re.search(r'Action Input:\s*(.+)', response)
                
                if action_match and input_match:
                    tool_name = action_match.group(1).strip()
                    tool_input = input_match.group(1).strip()
                    
                    result = FullAgent._call_tool(tool_name, tool_input)
                    memory.append(f"调用 {tool_name}: {result}")
            else:
                memory.append(response)
        
        return "抱歉，处理超时，请尝试简化您的问题。"
    
    @staticmethod
    def _call_tool(tool_name, tool_input):
        """调用工具"""
        params = {}
        if '=' in tool_input:
            parts = tool_input.split(',')
            for p in parts:
                if '=' in p:
                    key, val = p.split('=', 1)
                    params[key.strip()] = val.strip()
        
        if tool_name == 'read_wiki':
            room = params.get('room_name', params.get('room', ''))
            content = LightRouter._read_wiki(room)
            return content[:500] if content else f"未找到 {room} 的 Wiki 页面"
        
        elif tool_name in ['query_bills', 'get_room_bills']:
            room = params.get('room_name', params.get('room', ''))
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_room_bills', room_name=room, month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_usage', 'get_room_usage']:
            room = params.get('room_name', params.get('room', ''))
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_room_usage', room_name=room, month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_overdue', 'get_overdue_rooms']:
            result = ToolExecutor.execute('get_overdue_rooms')
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_overview', 'get_overview_stats']:
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_overview_stats', month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        elif tool_name in ['query_public', 'get_public_usage']:
            month = params.get('month', datetime.now().strftime('%Y-%m'))
            result = ToolExecutor.execute('get_public_usage', month=month)
            return json.dumps(result, ensure_ascii=False, indent=2)
        
        else:
            return f"未知工具：{tool_name}"