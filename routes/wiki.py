# routes/wiki.py
from flask import Blueprint, render_template, request, jsonify
import markdown
import os
from models import db, Room, TenancyRecord, RentBill

bp = Blueprint('wiki', __name__, url_prefix='/wiki')

WIKI_ROOT = 'wiki'

@bp.route('/')
def index():
    """Wiki 首页"""
    # 生成知识库目录树
    tree = build_wiki_tree()
    
    # 统计概览
    stats = {
        'total_rooms': Room.query.filter_by(status='active').count(),
        'rented': TenancyRecord.query.filter_by(status='active').count(),
        'vacant': Room.query.filter_by(room_type='分户出租', status='active').count() - TenancyRecord.query.filter_by(status='active').count(),
        'bills_this_month': RentBill.query.filter(
            RentBill.period_start >= datetime.now().replace(day=1)
        ).count()
    }
    
    return render_template('wiki/index.html', tree=tree, stats=stats)

@bp.route('/page/<path:page_path>')
def view_page(page_path):
    """查看 Wiki 页面"""
    full_path = os.path.join(WIKI_ROOT, page_path + '.md')
    if not os.path.exists(full_path):
        # 如果页面不存在，尝试从数据库动态生成
        content = generate_wiki_page(page_path)
    else:
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
    
    # Markdown → HTML
    html_content = markdown.markdown(
        content,
        extensions=['extra', 'nl2br', 'linkify']
    )
    
    # 提取标题
    title = page_path.split('/')[-1].replace('-', ' ')
    
    return render_template('wiki/page.html', 
                         title=title, 
                         content=html_content,
                         raw=content,
                         page_path=page_path)

@bp.route('/edit/<path:page_path>', methods=['GET', 'POST'])
def edit_page(page_path):
    """编辑 Wiki 页面"""
    full_path = os.path.join(WIKI_ROOT, page_path + '.md')
    
    if request.method == 'POST':
        content = request.form.get('content')
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return redirect(url_for('wiki.view_page', page_path=page_path))
    
    if os.path.exists(full_path):
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
    else:
        content = f"# {page_path.split('/')[-1]}\n\n待补充..."
    
    return render_template('wiki/edit.html', 
                         page_path=page_path, 
                         content=content)

@bp.route('/api/search')
def search():
    """搜索 Wiki"""
    query = request.args.get('q', '')
    results = search_wiki(query)
    return jsonify(results)

@bp.route('/api/refresh')
def refresh():
    """触发 AI 重新生成知识库"""
    # 调用 AI 更新 wiki
    return jsonify({'status': 'started'})