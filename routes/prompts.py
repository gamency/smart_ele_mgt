# routes/prompts.py
from flask import Blueprint, render_template, request, jsonify
from agent.prompt_manager import PromptManager
import os
import yaml

bp = Blueprint('prompts', __name__, url_prefix='/setup/prompts')
pm = PromptManager()

# ===== 页面路由 =====
@bp.route('/')
def index():
    """Prompt 管理页面"""
    return render_template('prompts/index.html')


# ===== API 路由 =====
@bp.route('/api/list', methods=['GET'])
def api_list():
    """获取指定分类的文件列表"""
    category = request.args.get('category', 'personas')
    
    if category == 'personas':
        files = list(pm.prompts_dir.glob('personas/*.yaml'))
        items = []
        for f in files:
            with open(f, 'r', encoding='utf-8') as fp:
                data = yaml.safe_load(fp)
                items.append({
                    'name': f.stem,
                    'description': data.get('description', ''),
                    'order': data.get('order', 0)
                })
    elif category == 'sections':
        files = list(pm.prompts_dir.glob('sections/*.md'))
        items = []
        for f in files:
            # 解析 frontmatter 获取 order
            content = f.read_text(encoding='utf-8')
            order = 0
            if content.startswith('---'):
                parts = content.split('---', 2)
                if len(parts) >= 3:
                    try:
                        meta = yaml.safe_load(parts[1])
                        order = meta.get('order', 0)
                    except:
                        pass
            items.append({
                'name': f.stem,
                'order': order
            })
    elif category == 'templates':
        files = list(pm.prompts_dir.glob('templates/*.yaml'))
        items = []
        for f in files:
            with open(f, 'r', encoding='utf-8') as fp:
                data = yaml.safe_load(fp)
                items.append({
                    'name': f.stem,
                    'description': data.get('description', ''),
                    'version': data.get('version', '1.0')
                })
    else:
        return jsonify({'error': '无效的分类'}), 400
    
    # 按 order 排序
    items.sort(key=lambda x: x.get('order', 0))
    return jsonify({'items': items, 'category': category})


@bp.route('/api/content', methods=['GET'])
def api_get_content():
    """获取指定文件内容"""
    category = request.args.get('category', 'personas')
    name = request.args.get('name')
    
    if not name:
        return jsonify({'error': '缺少文件名'}), 400
    
    # 构建文件路径
    if category == 'personas':
        file_path = pm.prompts_dir / 'personas' / f'{name}.yaml'
    elif category == 'sections':
        file_path = pm.prompts_dir / 'sections' / f'{name}.md'
    elif category == 'templates':
        file_path = pm.prompts_dir / 'templates' / f'{name}.yaml'
    else:
        return jsonify({'error': '无效的分类'}), 400
    
    if not file_path.exists():
        return jsonify({'error': '文件不存在'}), 404
    
    content = file_path.read_text(encoding='utf-8')
    return jsonify({
        'name': name,
        'category': category,
        'content': content,
        'path': str(file_path)
    })


@bp.route('/api/content', methods=['PUT'])
def api_update_content():
    """更新文件内容并重载"""
    data = request.get_json()
    category = data.get('category', 'personas')
    name = data.get('name')
    content = data.get('content')
    
    if not name or content is None:
        return jsonify({'error': '缺少必要参数'}), 400
    
    # 构建文件路径
    if category == 'personas':
        file_path = pm.prompts_dir / 'personas' / f'{name}.yaml'
    elif category == 'sections':
        file_path = pm.prompts_dir / 'sections' / f'{name}.md'
    elif category == 'templates':
        file_path = pm.prompts_dir / 'templates' / f'{name}.yaml'
    else:
        return jsonify({'error': '无效的分类'}), 400
    
    # 写入文件
    try:
        file_path.write_text(content, encoding='utf-8')
    except Exception as e:
        return jsonify({'error': f'写入失败: {str(e)}'}), 500
    
    # 重载 Prompt Manager
    try:
        pm.reload()
    except Exception as e:
        return jsonify({'error': f'重载失败: {str(e)}'}), 500
    
    return jsonify({'status': 'ok', 'message': '已保存并重载'})


@bp.route('/api/reload', methods=['POST'])
def api_reload():
    """手动触发重载"""
    try:
        pm.reload()
        return jsonify({'status': 'ok', 'message': '重载完成'})
    except Exception as e:
        return jsonify({'error': f'重载失败: {str(e)}'}), 500