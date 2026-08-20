# agent/routing/quick_matcher.py
"""
第1层：快速关键词匹配，不走 LLM
"""

import re


class QuickMatcher:
    @staticmethod
    def match(question):
        question_lower = question.lower()
        room = QuickMatcher._extract_room(question)
        
        if any(kw in question_lower for kw in ['月租金', '每月租金', '租金多少']):
            if room:
                return QuickMatcher._get_room_rent(room)
            return "请告诉我需要查询哪个房间的月租金（如：205）。"
        
        if any(kw in question_lower for kw in ['押金多少', '押金是']):
            if room:
                return QuickMatcher._get_room_deposit(room)
            return "请告诉我需要查询哪个房间的押金（如：205）。"
        
        if any(kw in question_lower for kw in ['租客是谁', '谁租了']):
            if room:
                return QuickMatcher._get_room_tenant(room)
            return "请告诉我需要查询哪个房间的租客（如：205）。"
        
        return None
    
    @staticmethod
    def _extract_room(text):
        match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', text)
        return match.group(1) if match else None
    
    @staticmethod
    def _get_room_rent(room_name):
        from models import Room, TenancyRecord
        room = Room.query.filter_by(name=room_name).first()
        if not room:
            return f"未找到房间 {room_name}。"
        tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
        if not tenancy:
            return f"{room_name} 当前无活跃租约。"
        return f"{room_name} 月租金是 ¥{tenancy.monthly_rent:.2f}。"
    
    @staticmethod
    def _get_room_deposit(room_name):
        from models import Room, TenancyRecord
        room = Room.query.filter_by(name=room_name).first()
        if not room:
            return f"未找到房间 {room_name}。"
        tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
        if not tenancy:
            return f"{room_name} 当前无活跃租约。"
        return f"{room_name} 押金是 ¥{tenancy.deposit or 0:.2f}。"
    
    @staticmethod
    def _get_room_tenant(room_name):
        from models import Room, TenancyRecord
        room = Room.query.filter_by(name=room_name).first()
        if not room:
            return f"未找到房间 {room_name}。"
        tenancy = TenancyRecord.query.filter_by(room_id=room.id, status='active').first()
        if not tenancy:
            return f"{room_name} 当前无活跃租约。"
        return f"{room_name} 租客是 {tenancy.tenant_name}。"