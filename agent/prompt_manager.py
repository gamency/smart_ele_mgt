# agent/prompt_manager.py
"""
Prompt 管理器：负责加载、缓存、组装所有 Prompt
"""

import os
import yaml
from pathlib import Path
from datetime import datetime


class PromptManager:
    """Prompt 管理器"""
    
    def __init__(self, prompts_dir='agent/prompts'):
        self.prompts_dir = Path(prompts_dir)
        self._personas = {}
        self._sections = []
        self._templates = {}
        self._variables = {}
        self._loaded_at = None
        self._load_all()
    
    def _load_all(self):
        """加载所有 Prompt 文件"""
        self._load_personas()
        self._load_sections()
        self._load_templates()
        self._load_variables()
        self._loaded_at = datetime.now()
        print(f"✅ Prompt 管理器加载完成，共 {len(self._personas)} 个 Persona, {len(self._sections)} 个 Section, {len(self._templates)} 个模板")
    
    def _load_personas(self):
        """加载 persona 配置"""
        personas_dir = self.prompts_dir / 'personas'
        if personas_dir.exists():
            for file in personas_dir.glob('*.yaml'):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        data = yaml.safe_load(f)
                        self._personas[data.get('name', file.stem)] = data
                except Exception as e:
                    print(f"⚠️ 加载 Persona {file.name} 失败: {e}")
    
    def _load_sections(self):
        """加载 Prompt 段"""
        sections_dir = self.prompts_dir / 'sections'
        self._sections = []
        if sections_dir.exists():
            for file in sections_dir.glob('*.md'):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        content = f.read()
                    
                    # 解析 frontmatter
                    meta = {'order': 0}
                    if content.startswith('---'):
                        parts = content.split('---', 2)
                        if len(parts) >= 3:
                            frontmatter = yaml.safe_load(parts[1])
                            if frontmatter:
                                meta.update(frontmatter)
                            content = parts[2].strip()
                    
                    self._sections.append({
                        'name': file.stem,
                        'content': content,
                        'order': meta.get('order', 0),
                        'file': str(file)
                    })
                except Exception as e:
                    print(f"⚠️ 加载 Section {file.name} 失败: {e}")
            
            # 按 order 排序
            self._sections.sort(key=lambda x: x['order'])
    
    def _load_templates(self):
        """加载 Prompt 模板"""
        templates_dir = self.prompts_dir / 'templates'
        if templates_dir.exists():
            for file in templates_dir.glob('*.yaml'):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        data = yaml.safe_load(f)
                        self._templates[data.get('name', file.stem)] = data
                except Exception as e:
                    print(f"⚠️ 加载模板 {file.name} 失败: {e}")
    
    def _load_variables(self):
        """加载变量配置"""
        var_file = self.prompts_dir / 'variables' / 'context.yaml'
        if var_file.exists():
            try:
                with open(var_file, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    self._variables = data.get('variables', {})
            except Exception as e:
                print(f"⚠️ 加载变量配置失败: {e}")
    
    def get_persona(self, name='default'):
        """获取 persona"""
        return self._personas.get(name, self._personas.get('default', {}))
    
    def get_template(self, name):
        """获取模板"""
        return self._templates.get(name)
    
    def get_sections(self):
        """获取所有 Prompt 段"""
        return self._sections
    
    def render_template(self, template_name, context=None):
        """渲染模板"""
        template = self.get_template(template_name)
        if not template:
            return None
        
        content = template.get('template', '')
        if context:
            for key, value in context.items():
                content = content.replace(f'{{{{{key}}}}}', str(value) if value is not None else '')
        
        return content
    
    def assemble_system_prompt(self, persona_name='default', extra_context=None):
        """组装完整的系统 Prompt（用于 Full Agent）"""
        context = extra_context or {}
        parts = []
        
        # 1. 添加 persona
        persona = self.get_persona(persona_name)
        if persona:
            parts.append(persona.get('content', ''))
        
        # 2. 添加所有 sections
        for section in self._sections:
            content = section['content']
            for key, value in context.items():
                content = content.replace(f'{{{{{key}}}}}', str(value) if value is not None else '')
            parts.append(content)
        
        return '\n\n'.join(parts)
    
    def reload(self):
        """重新加载所有 Prompt"""
        print("🔄 重新加载 Prompt...")
        self._load_all()
    
    def list_personas(self):
        """列出所有 persona"""
        return list(self._personas.keys())
    
    def list_templates(self):
        """列出所有模板"""
        return list(self._templates.keys())
    
    def list_sections(self):
        """列出所有 section"""
        return [s['name'] for s in self._sections]
    
    def get_section(self, name):
        """获取指定 section"""
        for s in self._sections:
            if s['name'] == name:
                return s
        return None