# agent/core/memory.py
"""
记忆管理：对话历史、上下文状态
"""

class AgentMemory:
    def __init__(self, max_history=20):
        self.history = []
        self.context = {}
        self.max_history = max_history
    
    def add_user_message(self, content):
        self.history.append({"role": "user", "content": content})
        self._trim()
    
    def add_assistant_message(self, content):
        self.history.append({"role": "assistant", "content": content})
        self._trim()
    
    def add_system_message(self, content):
        self.history.append({"role": "system", "content": content})
        self._trim()
    
    def update_context(self, key, value):
        self.context[key] = value
    
    def get_context(self, key=None):
        if key:
            return self.context.get(key)
        return self.context
    
    def _trim(self):
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
    
    def get_recent(self, count=5):
        return self.history[-count:]
    
    def clear(self):
        self.history = []
        self.context = {}