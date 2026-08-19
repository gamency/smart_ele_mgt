# routes/assistant.py
from flask import Blueprint, request, jsonify, session
from datetime import datetime
import json
from utils.llm_client import call_llm
from utils.assistant_tools import TOOLS, TOOL_FUNCTIONS, execute_tool
from utils.wiki_sync import read_wiki_page, WIKI_ROOT
import os

bp = Blueprint('assistant', __name__, url_prefix='/api/assistant')


def search_wiki_for_room(room_name):
    """查找房间相关的 Wiki 页面"""
    # 尝试多个可能的路径
    paths = [
        f"房屋结构/房间-{room_name}.md",
        f"房屋结构/房间-{room_name}.md",
        f"租约/租约-{room_name}",
    ]
    
    for path in paths:
        content = read_wiki_page(path)
        if content:
            return path, content
    
    # 模糊搜索
    if os.path.exists(WIKI_ROOT):
        for root, dirs, files in os.walk(WIKI_ROOT):
            for file in files:
                if file.endswith('.md') and room_name in file:
                    full_path = os.path.join(root, file)
                    with open(full_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    rel_path = os.path.relpath(full_path, WIKI_ROOT).replace('\\', '/').replace('.md', '')
                    return rel_path, content
    
    return None, None


def build_intent_prompt(question):
    """构建意图识别 Prompt"""
    tools_desc = "\n".join([
        f"- {t['name']}: {t['description']}" for t in TOOLS
    ])
    
    return f"""
你是一个意图识别助手。用户问了一个关于房屋管理的问题。

用户问题：{question}

可用工具：
{tools_desc}

请判断：
1. 如果问题需要查询实时数据（当月账单、最新用量、逾期状态等），返回工具名和参数
2. 如果问题只需要读 Wiki（租金标准、租约条款、押金规则等），返回 "wiki_only"
3. 如果问题需要工具 + Wiki，返回 "both:工具名"

返回格式（必须是有效的 JSON）：
{{"action": "wiki_only"}}
或
{{"action": "tool:get_room_bills", "params": {{"room_name": "205"}}}}
或
{{"action": "both:get_room_bills", "params": {{"room_name": "205"}}}}

注意：
- 如果用户指定了房间名，提取出来作为参数
- 如果用户问"这个月"，用当前月份 {datetime.now().strftime('%Y-%m')}
- 只返回 JSON，不要其他内容
"""


def extract_room_name(question):
    """从问题中提取房间名"""
    import re
    # 匹配常见房间名：201, 205, 301, 406 等
    match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', question)
    if match:
        return match.group(1)
    return None


def parse_intent_response(response):
    """解析意图识别结果"""
    try:
        # 尝试解析 JSON
        result = json.loads(response)
        return result
    except json.JSONDecodeError:
        # 如果返回的不是 JSON，尝试提取
        if 'wiki_only' in response:
            return {"action": "wiki_only"}
        return {"action": "wiki_only"}


@bp.route('/chat', methods=['POST'])
def chat():
    """智能体对话接口"""
    data = request.get_json()
    question = data.get('message', '')
    history = data.get('history', [])
    
    # 1. 意图识别
    intent_prompt = build_intent_prompt(question)
    try:
        intent_response = call_llm([
            {"role": "user", "content": intent_prompt}
        ], temperature=0.1)
        
        print(f"📝 意图识别结果: {intent_response[:200]}")
        intent = parse_intent_response(intent_response)
    except Exception as e:
        print(f"⚠️ 意图识别失败: {e}")
        intent = {"action": "wiki_only"}
    
    action = intent.get('action', 'wiki_only')
    params = intent.get('params', {})
    
    # 提取房间名（如果参数中没有）
    if 'room_name' not in params:
        room_name = extract_room_name(question)
        if room_name:
            params['room_name'] = room_name
    
    # 2. 获取 Wiki 内容
    wiki_content = None
    room_name = params.get('room_name')
    if room_name:
        path, content = search_wiki_for_room(room_name)
        if content:
            wiki_content = content
            print(f"📄 找到 Wiki: {path}")
    
    # 3. 执行工具（如果需要）
    tool_result = None
    tool_name = None
    
    if 'tool' in action:
        # 提取工具名
        if ':' in action:
            tool_name = action.split(':')[1]
        elif isinstance(action, str):
            tool_name = action
        
        if tool_name and tool_name in TOOL_FUNCTIONS:
            print(f"🔧 调用工具: {tool_name}, params: {params}")
            try:
                tool_result = execute_tool(tool_name, **params)
                print(f"✅ 工具结果: {json.dumps(tool_result, ensure_ascii=False)[:200]}")
            except Exception as e:
                tool_result = {"error": str(e)}
    
    # 4. 构建最终回答
    system_prompt = """
你是一个专业的房屋管理助手，帮助房东管理出租房。

回答要求：
1. 使用中文，房东视角，专业但友好
2. 如果提供了实时数据，优先使用实时数据
3. 如果提供了 Wiki 知识，可以结合作为背景
4. 数据要清晰，金额保留两位小数
5. 如果某个数据不可用，友好地告诉用户
6. 可以用表格或列表呈现数据
"""
    
    user_prompt = f"用户问题：{question}\n\n"
    
    if wiki_content:
        user_prompt += f"## 背景知识（来自 Wiki）\n{wiki_content[:2000]}\n\n"
    
    if tool_result:
        user_prompt += f"## 实时数据\n{json.dumps(tool_result, ensure_ascii=False, indent=2)}\n\n"
    
    if not wiki_content and not tool_result:
        user_prompt += "（没有找到相关信息）\n\n"
    
    user_prompt += "请回答用户的问题。如果信息不足，请告诉用户需要补充什么信息。"
    
    try:
        answer = call_llm([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ], temperature=0.3)
        
        return jsonify({
            "response": answer,
            "intent": intent,
            "tool_used": tool_name,
            "wiki_used": wiki_content is not None
        })
    except Exception as e:
        return jsonify({
            "response": f"抱歉，我暂时无法回答这个问题：{str(e)}",
            "error": str(e)
        }), 500