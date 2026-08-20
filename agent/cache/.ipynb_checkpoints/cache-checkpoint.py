# agent/cache/cache.py
"""
智能体缓存 - 相同问题5分钟内不重复调用 LLM
"""

import hashlib
import json
from datetime import datetime, timedelta
from collections import OrderedDict


class AgentCache:
    def __init__(self, max_size=100, ttl_seconds=300):
        self.cache = OrderedDict()
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
    
    def _hash_question(self, question, context=None):
        """生成问题哈希"""
        key_data = question
        if context:
            key_data += json.dumps(context, sort_keys=True)
        return hashlib.md5(key_data.encode('utf-8')).hexdigest()
    
    def get(self, question, context=None):
        """获取缓存"""
        key = self._hash_question(question, context)
        if key not in self.cache:
            return None
        
        entry = self.cache[key]
        if datetime.now() - entry['timestamp'] > timedelta(seconds=self.ttl_seconds):
            del self.cache[key]
            return None
        
        self.cache.move_to_end(key)
        return entry['response']
    
    def set(self, question, response, context=None):
        """设置缓存"""
        key = self._hash_question(question, context)
        self.cache[key] = {
            'response': response,
            'timestamp': datetime.now()
        }
        if len(self.cache) > self.max_size:
            self.cache.popitem(last=False)
    
    def clear(self):
        """清空缓存"""
        self.cache.clear()