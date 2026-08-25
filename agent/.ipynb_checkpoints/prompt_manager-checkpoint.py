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

        def get_dynamic_section(self, name, context=None):
        """
        获取动态生成的 Section（不从文件读取，而是运行时生成）
        目前支持: 'facts' - 全局事实表
        """
        if name == 'facts':
            return self._generate_facts_section()
        return None
    
    def _generate_facts_section(self):
        """生成全局事实表 Section"""
        facts_content = ""
        try:
            # 获取应用上下文
            from flask import current_app
            
            def _query_db():
                from models import db, Room, TenancyRecord
                tenancies = TenancyRecord.query.filter_by(status='active').all()
                room_rents = []
                for t in tenancies:
                    room = t.room
                    if room:
                        room_rents.append(f"  - {room.name}: ¥{t.monthly_rent}/月 (租客: {t.tenant_name})")
                
                all_rooms = Room.query.filter_by(status='active', room_type='分户出租').all()
                total_rooms = len(all_rooms)
                active_tenancies = len(tenancies)
                
                if not room_rents:
                    return "\n## 房屋全局信息（当前实时数据）\n\n- 当前暂无生效租约\n"
                
                return f"""
## 房屋全局信息（当前实时数据）

- 总分户房间数：{total_rooms}
- 当前有租约的房间：{active_tenancies}
- 各房间月租（生效租约）：
{chr(10).join(room_rents)}
"""
            
            try:
                # Web 模式：复用当前上下文
                current_app
                facts_content = _query_db()
            except RuntimeError:
                # CLI 模式：创建临时上下文
                from app import create_app
                app = create_app()
                with app.app_context():
                    facts_content = _query_db()
                    
        except Exception as e:
            print(f"⚠️ 生成事实表失败: {e}")
            facts_content = "\n## 房屋全局信息\n\n（暂时无法加载，请稍后重试）\n"
        
        return {
            'name': 'facts',
            'content': facts_content,
            'order': 1,  # 放在 tools_section 之后
            'dynamic': True
        }
    
    def get_section(self, name):
        """获取 Section（支持动态生成）"""
        # 先检查是否是动态 Section
        if name == 'facts':
            return self.get_dynamic_section('facts')
        # 否则从文件加载（原有逻辑）
        for s in self._sections:
            if s['name'] == name:
                return s
        return None
