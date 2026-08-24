# agent/wiki_retriever.py
"""
Wiki 语义检索模块
支持按意图分类检索，而非简单的关键词匹配
"""

import os
import re
from pathlib import Path
from datetime import datetime
import json

from agent.prompt_manager import PromptManager
from utils.llm_client import call_llm, call_llm_with_retry


# ===== Prompt Manager 单例 =====
_prompt_manager = None

def get_prompt_manager():
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager


class WikiRetriever:
    """Wiki 语义检索器"""
    
    # 分类与目录的映射
    CATEGORY_MAP = {
        '房屋结构': '房屋结构',
        '租约': '租约',
        '财务': '财务',
        '设备': '设备',
        '用量': '用量',
    }
    
    # 分类对应的关键词（降级用）
    FALLBACK_KEYWORDS = {
        '租约': ['租金', '租客', '押金', '租期', '合同', '月租', '房租', '租赁'],
        '财务': ['账单', '电费', '水费', '应收', '实收', '欠费', '逾期', '对账', '收入', '支出'],
        '设备': ['维修', '保养', '故障', '电梯', '空气能', '太阳能', '设备', '检修'],
        '用量': ['用电', '用水', '抄表', '读数', '度数', '吨数', '用量', '消耗'],
        '房屋结构': ['房间', '楼层', '面积', '朝向', '配置', '户型'],
    }
    
    def __init__(self, wiki_root='wiki'):
        self.wiki_root = Path(wiki_root)
    
    # ================================================================
    # 意图分类
    # ================================================================
    
    def classify_intent(self, question):
        """
        使用 LLM 分类问题意图
        返回: 分类名称（房屋结构/租约/财务/设备/用量）
        """
        pm = get_prompt_manager()
        prompt = pm.render_template('wiki_classify', {
            'question': question
        })
        
        # 如果模板渲染失败，使用降级方案
        if not prompt:
            return self._classify_intent_fallback(question)
        
        try:
            response = call_llm([
                {"role": "user", "content": prompt}
            ], temperature=0.1)
            
            # 清理响应
            category = response.strip()
            # 验证分类是否有效
            if category in self.CATEGORY_MAP:
                return category
            # 尝试从响应中提取关键词
            for cat in self.CATEGORY_MAP.keys():
                if cat in response:
                    return cat
            return '房屋结构'  # 默认
        except Exception as e:
            print(f"⚠️ LLM 分类失败，使用降级: {e}")
            return self._classify_intent_fallback(question)
    
    def _classify_intent_fallback(self, question):
        """降级：关键词匹配分类"""
        question_lower = question.lower()
        # 按优先级匹配
        for category, keywords in self.FALLBACK_KEYWORDS.items():
            for kw in keywords:
                if kw in question_lower:
                    return category
        return '房屋结构'  # 默认
    
    # ================================================================
    # 房间号提取
    # ================================================================
    
    def extract_room_name(self, text):
        """提取单个房间名（三位数字）"""
        match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', text)
        if match:
            return match.group(1)
        return None
    
    def extract_all_rooms(self, text):
        """提取所有房间名（支持多个）"""
        matches = re.findall(r'\b(10[0-9]|[1-9][0-9][0-9])\b', text)
        return matches
    
    def extract_room_from_filename(self, filename):
        """从文件名中提取房间号"""
        # 匹配 房间-205.md, 租约-205-张三.md, 账单-205-2026-08.md 等
        match = re.search(r'[-_](\d{3})[-_]', filename)
        if match:
            return match.group(1)
        # 匹配纯数字
        match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', filename)
        if match:
            return match.group(1)
        return None
    
    # ================================================================
    # Wiki 检索
    # ================================================================
    
    def retrieve(self, question, context=None):
        """
        检索 Wiki
        
        参数:
            question: 用户问题
            context: 上下文（可选）
        
        返回:
            (content, match_type, category, matched_file, all_matches)
            - content: Wiki 内容
            - match_type: 匹配类型（精确匹配/汇总页面/最近页面/未找到）
            - category: 分类
            - matched_file: 匹配的文件路径
            - all_matches: 所有匹配的文件列表（用于展示）
        """
        if context is None:
            context = {}
        
        # 1. 分类意图
        intent = self.classify_intent(question)
        category = self.CATEGORY_MAP.get(intent, '房屋结构')
        
        # 2. 提取房间号
        rooms = self.extract_all_rooms(question)
        room = rooms[0] if rooms else None
        
        # 3. 获取分类目录
        category_dir = self.wiki_root / category
        if not category_dir.exists():
            return None, '分类不存在', category, None, []
        
        all_files = list(category_dir.glob('*.md'))
        
        # 4. 如果有房间号，尝试精确匹配
        if room:
            # 尝试多种命名格式
            patterns = [
                f"房间-{room}.md",
                f"房间-{room}-*.md",
                f"租约-{room}-*.md",
                f"账单-{room}-*.md",
                f"用量-{room}-*.md",
            ]
            
            for pattern in patterns:
                matches = list(category_dir.glob(pattern))
                if matches:
                    # 取第一个匹配
                    matched = matches[0]
                    content = matched.read_text(encoding='utf-8')
                    return content, '精确匹配', category, str(matched), [str(m) for m in matches]
        
        # 5. 尝试汇总页面
        summary_file = category_dir / 'index.md'
        if summary_file.exists():
            content = summary_file.read_text(encoding='utf-8')
            return content, '汇总页面', category, str(summary_file), [str(summary_file)]
        
        # 6. 尝试匹配包含房间号的页面（模糊匹配）
        if room:
            for md_file in all_files:
                if room in md_file.stem:
                    content = md_file.read_text(encoding='utf-8')
                    return content, '模糊匹配', category, str(md_file), [str(md_file)]
        
        # 7. 返回最近修改的页面（如果有）
        if all_files:
            # 按修改时间排序
            all_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
            matched = all_files[0]
            content = matched.read_text(encoding='utf-8')
            return content, '最近页面', category, str(matched), [str(m) for m in all_files[:3]]
        
        # 8. 未找到
        return None, '未找到', category, None, []
    
    # ================================================================
    # 批量检索
    # ================================================================
    
    def retrieve_batch(self, questions, context=None):
        """
        批量检索多个问题
        """
        results = {}
        for q in questions:
            results[q] = self.retrieve(q, context)
        return results
    
    # ================================================================
    # 获取 Wiki 信息
    # ================================================================
    
    def get_all_pages(self, category=None):
        """
        获取所有 Wiki 页面
        """
        pages = []
        search_root = self.wiki_root / category if category else self.wiki_root
        
        if search_root.exists():
            for md_file in search_root.glob('**/*.md'):
                if md_file.parent == search_root or md_file.parent.name != 'sections':
                    rel_path = md_file.relative_to(self.wiki_root)
                    pages.append({
                        'path': str(rel_path),
                        'category': str(rel_path.parent) if rel_path.parent != Path('.') else '根目录',
                        'name': md_file.stem,
                        'room': self.extract_room_from_filename(md_file.stem)
                    })
        return pages
    
    def get_category_summary(self, category):
        """
        获取分类摘要
        """
        category_dir = self.wiki_root / category
        if not category_dir.exists():
            return None
        
        pages = list(category_dir.glob('*.md'))
        return {
            'category': category,
            'page_count': len(pages),
            'pages': [p.stem for p in pages]
        }
    
    def get_all_categories(self):
        """
        获取所有分类及其页面数量
        """
        result = {}
        for category in self.CATEGORY_MAP.values():
            summary = self.get_category_summary(category)
            if summary:
                result[category] = summary['page_count']
            else:
                result[category] = 0
        return result
    
    # ================================================================
    # Wiki 搜索（简单关键词搜索）
    # ================================================================
    
    def search(self, query, category=None, max_results=5):
        """
        在 Wiki 中搜索关键词
        """
        results = []
        search_root = self.wiki_root / category if category else self.wiki_root
        
        if not search_root.exists():
            return results
        
        query_lower = query.lower()
        
        for md_file in search_root.glob('**/*.md'):
            try:
                content = md_file.read_text(encoding='utf-8')
                if query_lower in content.lower():
                    # 提取匹配片段
                    lines = content.split('\n')
                    snippet = ''
                    for line in lines:
                        if query_lower in line.lower():
                            snippet = line.strip()
                            break
                    if not snippet:
                        snippet = content[:200] + '...'
                    
                    rel_path = md_file.relative_to(self.wiki_root)
                    results.append({
                        'path': str(rel_path),
                        'name': md_file.stem,
                        'snippet': snippet,
                        'category': str(rel_path.parent) if rel_path.parent != Path('.') else '根目录'
                    })
                    
                    if len(results) >= max_results:
                        break
            except Exception:
                continue
        
        return results


# ================================================================
# 全局单例
# ================================================================

_retriever = None

def get_retriever():
    """获取 WikiRetriever 单例"""
    global _retriever
    if _retriever is None:
        _retriever = WikiRetriever()
    return _retriever


# ================================================================
# 便捷函数
# ================================================================

def retrieve_wiki(question, context=None):
    """便捷函数：检索 Wiki"""
    retriever = get_retriever()
    return retriever.retrieve(question, context)

def search_wiki(query, category=None, max_results=5):
    """便捷函数：搜索 Wiki"""
    retriever = get_retriever()
    return retriever.search(query, category, max_results)

def get_wiki_pages(category=None):
    """便捷函数：获取所有 Wiki 页面"""
    retriever = get_retriever()
    return retriever.get_all_pages(category)