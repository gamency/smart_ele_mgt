# agent/prompt_manager.py
"""
Prompt 管理器：负责加载、缓存、热更新所有 Prompt 文件
"""

import os
import yaml
import re
import json
from pathlib import Path
from datetime import datetime
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class PromptManager:
    def __init__(self, prompts_dir='agent/prompts'):
        self.prompts_dir = Path(prompts_dir)
        self.cache = {}
        self.variables = {}
        self.personas = {}
        self.templates = {}
        self.sections = {}
        self._load_all()
        self._start_watcher()
    
    def _load_all(self):
        """加载所有 Prompt 文件"""
        self._load_personas()
        self._load_sections()
        self._load_templates()
        self._load_variables()
    
    def _load_personas(self):
        """加载 persona 配置"""
        personas_dir = self.prompts_dir / 'personas'
        if personas_dir.exists():
            for file in personas_dir.glob('*.yaml'):
                with open(file, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    self.personas[data['name']] = data
    
    def _load_sections(self):
        """加载 Prompt 段"""
        sections_dir = self.prompts_dir / 'sections'
        if sections_dir.exists():
            for file in sections_dir.glob('*.md'):
                with open(file, 'r', encoding='utf-8') as f:
                    content = f.read()
                    # 解析 frontmatter（如果有）
                    if content.startswith('---'):
                        parts = content.split('---', 2)
                        import yaml
                        meta = yaml.safe_load(parts[1])
                        content = parts[2].strip()
                    else:
                        meta = {'order': 0}
                    self.sections[file.stem] = {
                        'content': content,
                        'order': meta.get('order', 0),
                        'file': str(file)
                    }
    
    def _load_templates(self):
        """加载 Prompt 模板"""
        templates_dir = self.prompts_dir / 'templates'
        if templates_dir.exists():
            for file in templates_dir.glob('*.yaml'):
                with open(file, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    self.templates[data['name']] = data
    
    def _load_variables(self):
        """加载变量配置"""
        var_file = self.prompts_dir / 'variables' / 'context.yaml'
        if var_file.exists():
            with open(var_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                self.variables = data.get('variables', {})
    
    def _start_watcher(self):
        """启动文件监控（热更新）"""
        # 使用 watchdog 监听文件变化
        # 简化版：每次请求前检查文件修改时间
    
    def get_persona(self, name='default'):
        """获取 persona"""
        return self.personas.get(name, self.personas.get('default', {}))
    
    def get_template(self, name):
        """获取模板"""
        return self.templates.get(name)
    
    def get_sections(self, sorted=True):
        """获取所有 Prompt 段"""
        sections = list(self.sections.values())
        if sorted:
            sections.sort(key=lambda x: x.get('order', 0))
        return sections
    
    def render(self, template_name, context=None):
        """渲染模板"""
        template = self.get_template(template_name)
        if not template:
            return None
        
        content = template.get('template', '')
        if context:
            for key, value in context.items():
                content = content.replace(f'{{{{{key}}}}}', str(value))
        
        return content
    
    def assemble_system_prompt(self, persona_name='default', extra_context=None):
        """组装完整的系统 Prompt"""
        context = extra_context or {}
        
        # 1. 获取 persona
        persona = self.get_persona(persona_name)
        
        # 2. 获取所有 sections（按 order 排序）
        sections = self.get_sections(sorted=True)
        
        # 3. 组装
        parts = []
        if persona:
            parts.append(persona.get('content', ''))
        
        for section in sections:
            content = section['content']
            # 替换变量
            for key, value in context.items():
                content = content.replace(f'{{{{{key}}}}}', str(value))
            parts.append(content)
        
        return '\n\n'.join(parts)
    
    def reload(self):
        """手动重新加载所有 Prompt"""
        self._load_all()