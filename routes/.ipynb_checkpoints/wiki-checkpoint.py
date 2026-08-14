# routes/wiki.py
import os
import markdown
from flask import Blueprint, render_template, request, jsonify, redirect, url_for
from datetime import datetime
from models import db, Room, TenancyRecord, RentBill
from utils.wiki_sync import sync_all, sync_room_page, sync_tenancy_page, sync_bill_page, sync_index_page

bp = Blueprint('wiki', __name__, url_prefix='/wiki')

WIKI_ROOT = 'wiki'


# ============================================================
# 辅助函数
# ============================================================

def build_wiki_tree():
    """构建 Wiki 目录树"""
    tree = []
    
    # 定义目录结构
    categories = {
        '房屋结构': '房屋结构',
        '租约': '租约',
        '财务': '财务',
        '设备': '设备',
        '用量': '用量',
    }
    
    for display_name, dir_name in categories.items():
        category = {
            'name': display_name,
            'children': []
        }
        dir_path = os.path.join(WIKI_ROOT, dir_name)
        if os.path.exists(dir_path):
            for filename in sorted(os.listdir(dir_path)):
                if filename.endswith('.md'):
                    page_name = filename[:-3]  # 去掉 .md
                    category['children'].append({
                        'name': page_name,
                        'path': f"{dir_name}/{page_name}"
                    })
        tree.append(category)
    
    return tree


def search_wiki(query):
    """搜索 Wiki 页面"""
    results = []
    if not query:
        return results
    
    for root, dirs, files in os.walk(WIKI_ROOT):
        for file in files:
            if file.endswith('.md'):
                filepath = os.path.join(root, file)
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                    if query.lower() in content.lower():
                        rel_path = os.path.relpath(filepath, WIKI_ROOT)
                        rel_path = rel_path.replace('\\', '/').replace('.md', '')
                        # 提取标题
                        title = rel_path.split('/')[-1]
                        results.append({
                            'title': title,
                            'path': rel_path,
                            'snippet': content[:200].replace('\n', ' ')
                        })
    return results


def generate_wiki_page(page_path):
    """从数据库动态生成 Wiki 页面（当 .md 文件不存在时）"""
    # 根据路径解析
    parts = page_path.split('/')
    if len(parts) == 1:
        # 可能是房间名、租约名等
        name = parts[0]
        # 尝试匹配房间
        room = Room.query.filter_by(name=name).first()
        if room:
            return sync_room_page(room.id)
        # 尝试匹配租约
        tenancy = TenancyRecord.query.filter_by(tenant_name=name).first()
        if tenancy:
            return sync_tenancy_page(tenancy.id)
        return None
    elif len(parts) == 2:
        category, name = parts
        if category == '房屋结构':
            room_name = name.replace('房间-', '')
            room = Room.query.filter_by(name=room_name).first()
            if room:
                return sync_room_page(room.id)
        elif category == '租约':
            # 尝试解析租约
            tenancy = TenancyRecord.query.filter_by(tenant_name=name.replace('租约-', '')).first()
            if tenancy:
                return sync_tenancy_page(tenancy.id)
        elif category == '财务':
            # 解析账单
            bill_part = name.replace('账单-', '')
            parts2 = bill_part.split('-')
            if len(parts2) >= 2:
                room_name = parts2[0]
                month = parts2[1]
                room = Room.query.filter_by(name=room_name).first()
                if room:
                    # 查找该房间该月的账单
                    year, month_num = map(int, month.split('-'))
                    start_date = datetime(year, month_num, 1).date()
                    bill = RentBill.query.filter(
                        RentBill.room_id == room.id,
                        RentBill.period_start >= start_date,
                        RentBill.period_start <= datetime(year, month_num+1, 1).date() if month_num < 12 else datetime(year+1, 1, 1).date()
                    ).first()
                    if bill:
                        return sync_bill_page(bill.id)
        elif category == '用量':
            # 解析用量页面
            usage_part = name.replace('用量-', '')
            parts2 = usage_part.split('-')
            if len(parts2) >= 2:
                room_name = parts2[0]
                month = parts2[1]
                room = Room.query.filter_by(name=room_name).first()
                if room:
                    # 生成用量页面
                    from utils.wiki_sync import sync_usage_page
                    return sync_usage_page(room.id, month)
    return None


# ============================================================
# 路由
# ============================================================

@bp.route('/')
def index():
    """Wiki 首页"""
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
    
    # 最近更新的页面（从文件系统获取）
    recent_pages = []
    if os.path.exists(WIKI_ROOT):
        for root, dirs, files in os.walk(WIKI_ROOT):
            for file in files:
                if file.endswith('.md'):
                    filepath = os.path.join(root, file)
                    mtime = os.path.getmtime(filepath)
                    rel_path = os.path.relpath(filepath, WIKI_ROOT).replace('\\', '/').replace('.md', '')
                    title = rel_path.split('/')[-1]
                    # 读取摘要（前100字）
                    with open(filepath, 'r', encoding='utf-8') as f:
                        content = f.read()
                        summary = content[:150].replace('\n', ' ')
                    recent_pages.append({
                        'path': rel_path,
                        'title': title,
                        'summary': summary,
                        'updated_at': datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M'),
                        'category': rel_path.split('/')[0] if '/' in rel_path else ''
                    })
        recent_pages.sort(key=lambda x: x['updated_at'], reverse=True)
        recent_pages = recent_pages[:10]
    
    return render_template('wiki/index.html', tree=tree, stats=stats, recent_pages=recent_pages)


@bp.route('/page/<path:page_path>')
def view_page(page_path):
    """查看 Wiki 页面"""
    full_path = os.path.join(WIKI_ROOT, page_path + '.md')
    content = None
    
    if os.path.exists(full_path):
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
    else:
        # 尝试从数据库动态生成
        generated_path = generate_wiki_page(page_path)
        if generated_path:
            # 重新读取生成的文件
            if os.path.exists(full_path):
                with open(full_path, 'r', encoding='utf-8') as f:
                    content = f.read()
    
    if content is None:
        return render_template('wiki/page.html', 
                             title='页面不存在', 
                             content='<p>该页面尚未生成，请等待系统自动生成或手动创建。</p>',
                             page_path=page_path), 404
    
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
        if content is not None:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, 'w', encoding='utf-8') as f:
                f.write(content)
            flash('✅ 页面已保存', 'success')
            return redirect(url_for('wiki.view_page', page_path=page_path))
    
    if os.path.exists(full_path):
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
    else:
        # 尝试从数据库生成初始内容
        generated_path = generate_wiki_page(page_path)
        if generated_path and os.path.exists(full_path):
            with open(full_path, 'r', encoding='utf-8') as f:
                content = f.read()
        else:
            content = f"# {page_path.split('/')[-1]}\n\n待补充..."
    
    return render_template('wiki/edit.html', 
                         page_path=page_path, 
                         content=content)


@bp.route('/api/search')
def api_search():
    """搜索 Wiki"""
    query = request.args.get('q', '')
    results = search_wiki(query)
    return jsonify(results)


@bp.route('/api/refresh', methods=['GET', 'POST'])
def api_refresh():
    """触发 AI 重新生成知识库"""
    try:
        from utils.wiki_sync import sync_all
        result = sync_all()
        return jsonify({
            'status': 'ok',
            'message': f'同步完成：{result["rooms"]} 个房间，{result["tenancies"]} 个租约，{result["bills"]} 笔账单',
            'result': result
        })
    except Exception as e:
        return jsonify({'status': 'error', 'error': str(e)}), 500


@bp.route('/api/sync_all', methods=['POST'])
def api_sync_all():
    """手动触发全量同步（同 /api/refresh）"""
    return api_refresh()