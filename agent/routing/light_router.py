# agent/routing/light_router.py
import json
import re
from datetime import datetime
from utils.llm_client import call_llm_with_retry, rate_limit_wait
from agent.tools.registry import TOOL_FUNCTIONS
from agent.core.executor import ToolExecutor
from utils.wiki_sync import read_wiki_page
from agent.prompt_manager import PromptManager
from agent.wiki_retriever import get_retriever

# ===== Prompt Manager 单例 =====
_prompt_manager = None

def get_prompt_manager():
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager


class LightRouter:
    @staticmethod
    def route(question, context=None, history=None):
        """意图识别，返回 (decision, step_detail)"""
        if context is None:
            context = {}
        if history is None:
            history = []
        
        # 构建历史摘要
        history_summary = ""
        if history:
            recent = history[-4:]
            history_summary = "\n对话历史（最近几轮）：\n"
            for msg in recent:
                role = "用户" if msg.get('role') == 'user' else "助手"
                content = msg.get('content', '')[:100]
                history_summary += f"- {role}: {content}...\n"
        
        # ===== 使用 PromptManager 渲染模板 =====
        pm = get_prompt_manager()
        prompt = pm.render_template('light_router', {
            'question': question,
            'history_summary': history_summary
        })
        
        # 如果渲染失败，降级使用硬编码 Prompt
        if not prompt:
            from datetime import datetime
            prompt = f"""
你是一个意图识别助手。用户问了一个关于房屋管理的问题。

{history_summary}

用户问题：{question}

请判断这个问题需要什么来处理：

选项：
1. wiki_only - 只需要读知识库（问租金、押金、租约条款等）
2. need_tool - 需要查询数据库，但只是简单查询（"XX房间这个月账单多少"）
3. need_both - 需要知识库 + 数据库
4. complex - 复杂问题，需要多步推理和分析

【重要判断规则】
- 如果用户使用了以下关键词，应优先判断为 complex：
  - "分析"、"分析一下"、"帮我分析"、"评估"
  - "异常"、"正常吗"、"有没有问题"、"是否正常"
  - "趋势"、"变化"、"对比"、"比较"、"环比"
  - "为什么"、"怎么回事"、"原因"、"解释"
  - "建议"、"怎么办"、"如何"、"怎么处理"
  - "总结"、"汇报"、"报告"
  - "公共用电"、"公共区域"、"整栋"、"整体"

- 如果用户没有指定房间名，但问题是分析类/趋势类/异常类，应判断为 complex
- 只有用户明确问"XX房间的账单是多少"这类简单查询，且没有分析意图时，才使用 need_tool

注意：
- 如果用户指定了房间名，在参数中提取
- 如果用户指定了多个房间名，提取为数组
- 如果用户提到"这个月"，提取当前月份 {datetime.now().strftime('%Y-%m')}
- 如果用户提到"8月"，提取 2026-08

返回格式（必须是有效的 JSON）：
{{"type": "wiki_only"}}
或
{{"type": "need_tool", "tool": "get_room_bills", "params": {{"room_name": "205", "month": "2026-08"}}}}
或
{{"type": "need_tool", "tool": "get_room_bills", "params": {{"room_names": ["202", "204"], "month": "2026-08"}}}}
或
{{"type": "need_both", "tool": "get_room_bills", "params": {{"room_name": "205", "month": "2026-08"}}}}
或
{{"type": "complex"}}

只返回 JSON，不要其他内容。
"""
        
        step_detail = {
            "layer": 3,
            "name": "意图识别（LLM）",
            "icon": "🧠",
            "input": prompt,
            "output": None,
            "status": "processing"
        }
        
        try:
            response = call_llm_with_retry([
                {"role": "user", "content": prompt}
            ], temperature=0.1)
            decision = json.loads(response)
            step_detail["output"] = response
            step_detail["status"] = "success"
            return decision, step_detail
        except Exception as e:
            print(f"⚠️ 意图识别失败: {e}")
            step_detail["output"] = f"错误: {str(e)}"
            step_detail["status"] = "error"
            return {"type": "unclear", "hint": "未能理解您的问题，请重新表述"}, step_detail
    
    @staticmethod
    def execute(decision, question, context=None, history=None, debug=False):
        """执行决策，返回结果和步骤"""
        if context is None:
            context = {}
        if history is None:
            history = []
        
        decision_type = decision.get('type')
        steps = []
        
        # ===== 初始化所有可能使用的变量（防止 UnboundLocalError） =====
        wiki_content = None
        tool_result = None
        answer = None
        
        # ============================================================
        # 第4层：工具调用 / Wiki读取
        # ============================================================
        if decision_type == 'wiki_only':
            # 第4层：读取 Wiki（使用语义检索）
            wiki_step = {
                "layer": 4,
                "name": "读取 Wiki",
                "icon": "📄",
                "input": None,
                "output": None,
                "status": "processing"
            }
            
            # ===== 使用 WikiRetriever 进行语义检索 =====
            retriever = get_retriever()
            wiki_content, match_type, category, matched_file, all_matches = retriever.retrieve(question, context)
            
            wiki_step["input"] = f"问题: {question}\n分类: {category}"
            
            if wiki_content:
                wiki_step["output"] = f"✅ 找到匹配内容 ({match_type})\n来源: {matched_file}\n{wiki_content[:300]}..."
                wiki_step["status"] = "success"
                steps.append(wiki_step)
                
                # 生成回答
                result = LightRouter._format_answer(question, wiki_content, None, history, debug)
                answer = result.get('answer', '')
                
                # ===== 检测信息不足标记 =====
                if '<INSUFFICIENT>' in answer:
                    return {
                        "status": "defer",
                        "reason": "wiki_insufficient",
                        "message": answer.replace('<INSUFFICIENT>', '').strip(),
                        "category": category,
                        "question": question,
                        "wiki_step": wiki_step
                    }
                answer_step = LightRouter._build_answer_step(result, debug)
                if answer_step:
                    steps.append(answer_step)
                
                if debug:
                    return {**result, "wiki_step": wiki_step, "answer_step": answer_step}
                return result
            else:
                # ===== Wiki 未命中 → 转入 Full Agent =====
                wiki_step["output"] = f"❌ 未找到相关内容 (分类: {category})"
                wiki_step["status"] = "error"
                steps.append(wiki_step)
                
                # 返回 defer 状态，让 router 转入 Full Agent
                return {
                    "status": "defer",
                    "reason": "wiki_miss",
                    "message": f"在 '{category}' 分类下未找到相关内容",
                    "category": category,
                    "question": question,
                    "wiki_step": wiki_step
                }
        
        elif decision_type in ['need_tool', 'need_both']:
            # 第4层：工具调用
            tool_step = {
                "layer": 4,
                "name": "工具调用",
                "icon": "🔧",
                "input": None,
                "output": None,
                "status": "processing"
            }
            
            tool_name = decision.get('tool')
            params = decision.get('params', {})
            
            # 多房间参数处理
            batch_params = None
            if 'room_names' in params and isinstance(params['room_names'], list):
                tool_name = 'get_room_bills_batch'
                batch_params = {'room_names': params['room_names'], 'month': params.get('month')}
            elif 'room_name' in params and ',' in str(params['room_name']):
                names = [n.strip() for n in params['room_name'].split(',')]
                tool_name = 'get_room_bills_batch'
                batch_params = {'room_names': names, 'month': params.get('month')}
            
            if batch_params:
                params = batch_params
                tool_step["input"] = f"工具: {tool_name}\n参数: {json.dumps(params, ensure_ascii=False)}"
            else:
                # 补全参数
                if not params.get('room_name') and context.get('room_name'):
                    params['room_name'] = context['room_name']
                if not params.get('room_name'):
                    room_from_history = LightRouter._extract_room_from_history(history)
                    if room_from_history:
                        params['room_name'] = room_from_history
                if not params.get('month'):
                    params['month'] = datetime.now().strftime('%Y-%m')
                tool_step["input"] = f"工具: {tool_name}\n参数: {json.dumps(params, ensure_ascii=False)}"
            
            # 执行工具
            if tool_name and tool_name in TOOL_FUNCTIONS:
                try:
                    tool_result = ToolExecutor.execute(tool_name, **params)
                    tool_step["output"] = json.dumps(tool_result, ensure_ascii=False, indent=2)
                    tool_step["status"] = "success"
                except Exception as e:
                    tool_result = {"error": str(e)}
                    tool_step["output"] = f"❌ 执行失败: {str(e)}"
                    tool_step["status"] = "error"
            else:
                tool_step["output"] = f"❌ 未知工具: {tool_name}"
                tool_step["status"] = "error"
            
            steps.append(tool_step)
            
            # 第5层：读取 Wiki（如果 need_both）
            wiki_step = {
                "layer": 5,
                "name": "读取 Wiki",
                "icon": "📄",
                "input": "本次查询未触发 Wiki 读取",
                "output": "⏭️ 跳过（仅需工具调用，无需读取知识库）",
                "status": "skipped"
            }
            wiki_content = None
            
            if decision_type == 'need_both':
                room_to_read = params.get('room_name')
                if not room_to_read and params.get('room_names'):
                    room_to_read = params['room_names'][0] if params['room_names'] else None
                
                wiki_step["layer"] = 5
                wiki_step["name"] = "读取 Wiki"
                wiki_step["icon"] = "📄"
                wiki_step["status"] = "processing"
                wiki_step["input"] = f"查找房间: {room_to_read}" if room_to_read else "未指定房间名"
                
                if room_to_read:
                    wiki_content = LightRouter._read_wiki(room_to_read)
                    if wiki_content:
                        wiki_step["output"] = f"✅ 找到 {room_to_read} 的 Wiki 页面\n{wiki_content[:300]}{'...' if len(wiki_content) > 300 else ''}"
                        wiki_step["status"] = "success"
                    else:
                        wiki_step["output"] = f"❌ 未找到 {room_to_read} 的 Wiki 页面"
                        wiki_step["status"] = "error"
                else:
                    wiki_step["output"] = "⏭️ 跳过（未指定房间）"
                    wiki_step["status"] = "skipped"
                
                steps.append(wiki_step)
            
            # 第6层：生成回答
            result = LightRouter._format_answer(question, wiki_content, tool_result, history, debug)
            answer_step = LightRouter._build_answer_step(result, debug)
            if answer_step:
                steps.append(answer_step)
            
            if debug:
                return {
                    "status": "ok",
                    "answer": result.get("answer"),
                    "tool_step": tool_step,
                    "wiki_step": wiki_step,
                    "answer_step": answer_step,
                    "thinking_steps": result.get("thinking_steps", [])
                }
            return result
        
        elif decision_type == 'complex':
            return {"status": "defer", "reason": "complex"}
        
        else:
            result = {"status": "unclear", "hint": decision.get('hint', '请提供更多信息')}
            if debug:
                return result
            return result
    
    @staticmethod
    def _build_answer_step(result, debug):
        """构建回答步骤"""
        if not debug:
            return None
        
        answer = result.get("answer", "")
        thinking = result.get("thinking_steps", [])
        
        step = {
            "layer": 6,
            "name": "生成回答（LLM）",
            "icon": "🤖",
            "input": None,
            "output": answer[:500] + ("..." if len(answer) > 500 else ""),
            "status": "success",
            "children": []
        }
        
        if thinking:
            for t in thinking:
                step["children"].append({
                    "label": "💭 推理",
                    "content": t.get("content", "")
                })
        
        return step
    
    @staticmethod
    def _read_wiki(room_name):
        """读取 Wiki 页面（兼容旧方法）"""
        if not room_name:
            return None
        paths = [
            f"房屋结构/房间-{room_name}.md",
            f"租约/租约-{room_name}",
        ]
        for path in paths:
            content = read_wiki_page(path)
            if content:
                return content
        return None
    
    @staticmethod
    def _extract_room_from_history(history):
        """从对话历史中提取房间名"""
        if not history:
            return None
        import re
        for msg in reversed(history):
            if msg.get('role') == 'assistant':
                content = msg.get('content', '')
                match = re.search(r'\b(10[0-9]|[1-9][0-9][0-9])\b', content)
                if match:
                    return match.group(1)
        return None
    
    @staticmethod
    def _format_answer(question, wiki_content, tool_result, history=None, debug=False):
        """
        生成最终回答（增加信息充分性判断）
        """
        parts = []
        if debug:
            parts.append("你是一个房屋管理助手。请先输出你的详细思考过程（以'Thinking:'开头），然后输出最终答案（以'Answer:'开头）。")
            parts.append("思考过程中要分析用户问题、涉及的数据、如何得出结论。")
            parts.append("")
            parts.append("【重要】如果知识库或实时数据不足以完整回答用户问题，请在思考中明确指出，并在 Answer 中输出：")
            parts.append("'<INSUFFICIENT> 具体原因描述'")
        else:
            parts.append("你是一个房屋管理助手，需要根据以下信息回答用户问题。")
            parts.append("")
            parts.append("【重要】如果提供的信息不足以完整回答用户问题，请直接输出：")
            parts.append("'<INSUFFICIENT> 具体原因描述'")
        parts.append("")
        if history:
            recent = history[-2:] if len(history) >= 2 else history
            history_text = "\n".join([f"{'用户' if m['role']=='user' else '助手'}: {m['content'][:200]}" for m in recent])
            parts.append("对话历史摘要：")
            parts.append(history_text)
            parts.append("")
        parts.append(f"用户问题：{question}")
        parts.append("")
        if wiki_content:
            parts.append("## 知识库内容")
            parts.append(wiki_content[:1500])
            parts.append("")
        if tool_result:
            parts.append("## 实时数据")
            parts.append(json.dumps(tool_result, ensure_ascii=False, indent=2))
            parts.append("")
        parts.append("请回答用户的问题。")
        
        prompt = "\n".join(parts)
        
        try:
            response = call_llm_with_retry([
                {"role": "user", "content": prompt}], temperature=0.3)
            
            if debug:
                thinking = ""
                answer = response
                if "Thinking:" in response:
                    parts_split = response.split("Thinking:", 1)
                    if len(parts_split) > 1:
                        rest = parts_split[1]
                        if "Answer:" in rest:
                            thinking = rest.split("Answer:", 1)[0].strip()
                            answer = rest.split("Answer:", 1)[1].strip()
                        else:
                            thinking = rest.strip()
                            answer = "（未找到Answer部分）"
                
                thinking_steps = []
                if thinking:
                    lines = thinking.split('\n')
                    for line in lines:
                        if line.strip():
                            thinking_steps.append({
                                "type": "thinking",
                                "content": line.strip()
                            })
                return {
                    "status": "ok",
                    "answer": answer,
                    "thinking_steps": thinking_steps
                }
            else:
                return {"status": "ok", "answer": response}
        except Exception as e:
            return {"status": "ok", "answer": f"抱歉，生成回答失败：{str(e)}"}