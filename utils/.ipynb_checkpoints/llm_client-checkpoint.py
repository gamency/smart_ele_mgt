import os
import base64
import re
import json
import time
from datetime import datetime
import requests
from requests.adapters import HTTPAdapter, Retry
from PIL import Image
import io

try:
    from config import (
        ARK_API_KEY,
        ARK_API_ENDPOINT,
        DEFAULT_MODEL_ID,
        CONNECT_TIMEOUT,
        READ_TIMEOUT,
        MAX_RETRY,
        MAX_IMG_KB
    )
except ImportError:
    ARK_API_KEY = os.getenv("ARK_API_KEY", "")
    ARK_API_ENDPOINT = os.getenv("ARK_API_ENDPOINT", "")
    DEFAULT_MODEL_ID = os.getenv("DEFAULT_MODEL_ID", "")
    CONNECT_TIMEOUT = 30
    READ_TIMEOUT = 60
    MAX_RETRY = 3
    MAX_IMG_KB = 200


def is_http_link(path: str) -> bool:
    return path.startswith("http://") or path.startswith("https://")


def compress_image(file_path: str) -> bytes:
    img = Image.open(file_path)
    output = io.BytesIO()
    quality = 90
    while True:
        img.save(output, format="JPEG", quality=quality)
        size_kb = len(output.getvalue()) / 1024
        if size_kb <= MAX_IMG_KB or quality <= 30:
            break
        quality -= 10
        output.seek(0)
    return output.getvalue()


def local_file_to_data_uri(file_path: str) -> str:
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"图片不存在：{file_path}")
    img_bytes = compress_image(file_path)
    b64_str = base64.b64encode(img_bytes).decode("utf-8")
    return f"data:image/jpeg;base64,{b64_str}"


def extract_meter_read(api_resp: dict):
    """从方舟返回结果提取电表读数（兜底正则）"""
    output_list = api_resp.get("output", [])
    full_text = ""
    for seg in output_list:
        if seg["type"] == "message":
            for content in seg.get("content", []):
                if content["type"] == "output_text":
                    full_text += content["text"].strip()

    pattern = r"\d+\.\d+|\d+"
    all_nums = re.findall(pattern, full_text)
    float_nums = [x for x in all_nums if "." in x]
    if float_nums:
        return float_nums[0], full_text
    if all_nums:
        return all_nums[0], full_text
    return None, full_text


def ark_meter_recognize(img_path: str, model_id: str = None):
    """
    调用方舟大模型识别电表读数
    返回字典：
        success: bool
        reading: str 或 None
        raw_text: str (提取的读数)
        full_response: str (完整原始响应JSON)
        input_tokens: int
        output_tokens: int
        total_tokens: int
        cost_second: float
        error: str 或 None
        raw_response: dict
    """
    print("send to llm")
    prompt = """识别仪表屏幕上的读数，输出所有可见的数字，包括小数点。只输出数字和小数点，不要任何其他文字、单位或解释。"""

    retry_strategy = Retry(
        total=MAX_RETRY,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504]
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry_strategy))
    session.mount("http://", HTTPAdapter(max_retries=retry_strategy))

    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json"
    }

    if is_http_link(img_path):
        img_uri = img_path
    else:
        try:
            img_uri = local_file_to_data_uri(img_path)
        except Exception as e:
            return {
                'success': False,
                'reading': None,
                'raw_text': '',
                'full_response': '',
                'input_tokens': 0,
                'output_tokens': 0,
                'total_tokens': 0,
                'cost_second': 0,
                'error': f"图片处理失败：{str(e)}",
                'raw_response': None
            }

    payload = {
        "model": model_id if model_id else DEFAULT_MODEL_ID,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_image", "image_url": img_uri},
                    {"type": "input_text", "text": prompt}
                ]
            }
        ]
    }

    start_ts = time.time()
    try:
        resp = session.post(
            ARK_API_ENDPOINT,
            headers=headers,
            json=payload,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)
        )
        cost_sec = round(time.time() - start_ts, 2)
        resp_json = resp.json()

        if resp.status_code != 200:
            return {
                'success': False,
                'reading': None,
                'raw_text': '',
                'full_response': '',
                'input_tokens': 0,
                'output_tokens': 0,
                'total_tokens': 0,
                'cost_second': cost_sec,
                'error': f"HTTP {resp.status_code}: {resp_json.get('message', 'Unknown error')}",
                'raw_response': resp_json
            }

        usage = resp_json.get("usage", {})
        read_val, raw_text = extract_meter_read(resp_json)

        return {
            'success': True if read_val is not None else False,
            'reading': read_val,
            'raw_text': raw_text,
            'full_response': json.dumps(resp_json, ensure_ascii=False, indent=2),
            'input_tokens': usage.get("input_tokens", 0),
            'output_tokens': usage.get("output_tokens", 0),
            'total_tokens': usage.get("total_tokens", 0),
            'cost_second': cost_sec,
            'error': None if read_val is not None else "未提取到读数",
            'raw_response': resp_json
        }
    except Exception as e:
        cost_sec = round(time.time() - start_ts, 2)
        return {
            'success': False,
            'reading': None,
            'raw_text': '',
            'full_response': '',
            'input_tokens': 0,
            'output_tokens': 0,
            'total_tokens': 0,
            'cost_second': cost_sec,
            'error': str(e),
            'raw_response': None
        }

# utils/llm_client.py - 在文件末尾追加（不修改现有代码）

# ============================================================
# 新增：通用 LLM 调用（支持数据库配置 + 复用现有方舟配置）
# ============================================================

def get_llm_config_from_db():
    """
    从数据库读取 LLM 配置
    如果数据库没有配置，回退到 config.py 的配置（保持兼容）
    """
    try:
        from models import SystemConfig
        from flask import current_app
        
        # 尝试从数据库读取
        configs = SystemConfig.query.filter(
            SystemConfig.config_key.in_([
                'llm_provider',
                'llm_api_base',
                'llm_api_key',
                'llm_model',
                'llm_temperature',
            ])
        ).all()
        
        config_map = {c.config_key: c.config_value for c in configs}
        
        # 如果数据库有配置，使用数据库配置
        if config_map.get('llm_api_key'):
            return {
                'provider': config_map.get('llm_provider', '方舟'),
                'api_base': config_map.get('llm_api_base', ARK_API_ENDPOINT),
                'api_key': config_map.get('llm_api_key', ARK_API_KEY),
                'model': config_map.get('llm_model', DEFAULT_MODEL_ID),
                'temperature': float(config_map.get('llm_temperature', '0.3')),
            }
    except Exception as e:
        # 数据库读取失败，使用 config.py 配置
        print(f"读取数据库 LLM 配置失败，使用 config.py: {e}")
    
    # 回退：使用 config.py 的配置
    return {
        'provider': '方舟',
        'api_base': ARK_API_ENDPOINT,
        'api_key': ARK_API_KEY,
        'model': DEFAULT_MODEL_ID,
        'temperature': 0.3,
    }

def call_llm(messages, **kwargs):
    """
    通用 LLM 调用（用于 Wiki 生成、智能问答等）
    使用方舟 responses API
    """
    config = get_llm_config_from_db()
    
    if not config['api_key']:
        raise ValueError("LLM API Key 未配置，请先在系统设置中配置")
    
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json"
    }
    
    provider = config.get('provider', '方舟')
    
    print(f"\n🔍 [call_llm] 提供商: {provider}")
    print(f"🔍 [call_llm] 模型: {config['model']}")
    print(f"🔍 [call_llm] API地址: {config['api_base']}")
    print(f"🔍 [call_llm] 消息数量: {len(messages)}")
    
    if provider in ['方舟', 'ark', 'volc']:
        input_content = []
        system_text = ""
        for msg in messages:
            if msg['role'] == 'system':
                system_text = msg['content'] + "\n\n"
            elif msg['role'] == 'user':
                full_text = system_text + msg['content']
                input_content.append({
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": full_text}
                    ]
                })
                system_text = ""
            elif msg['role'] == 'assistant':
                input_content.append({
                    "role": "assistant",
                    "content": [
                        {"type": "input_text", "text": msg['content']}
                    ]
                })
        
        payload = {
            "model": config['model'],
            "input": input_content,
            "temperature": kwargs.get('temperature', config['temperature'])
        }
        print(f"🔍 [call_llm] 请求体(方舟): {json.dumps(payload, ensure_ascii=False)[:500]}...")
    else:
        payload = {
            "model": config['model'],
            "messages": messages,
            "temperature": kwargs.get('temperature', config['temperature']),
        }
        print(f"🔍 [call_llm] 请求体(OpenAI): {json.dumps(payload, ensure_ascii=False)[:500]}...")
    
    if 'max_tokens' in kwargs:
        payload['max_tokens'] = kwargs['max_tokens']
    
    retry_strategy = Retry(
        total=MAX_RETRY,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504]
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry_strategy))
    session.mount("http://", HTTPAdapter(max_retries=retry_strategy))
    
    try:
        print(f"⏳ [call_llm] 发送请求到: {config['api_base']}")
        resp = session.post(
            config['api_base'],
            headers=headers,
            json=payload,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)
        )
        
        print(f"📡 [call_llm] HTTP状态码: {resp.status_code}")
        
        if resp.status_code != 200:
            print(f"❌ [call_llm] 响应错误: {resp.text[:500]}")
            error_msg = f"HTTP {resp.status_code}: {resp.text[:200]}"
            raise Exception(error_msg)
        
        result = resp.json()
        print(f"✅ [call_llm] 响应结构 keys: {result.keys()}")
        
        # 方舟 responses API 响应格式
        if 'output' in result and len(result['output']) > 0:
            # 遍历 output，找到 type == 'message' 的元素
            for output_item in result['output']:
                if output_item.get('type') == 'message':
                    print(f"   ✅ 找到 message 类型元素")
                    if 'content' in output_item and len(output_item['content']) > 0:
                        content_item = output_item['content'][0]
                        if 'text' in content_item:
                            print(f"   ✅ content text: {content_item['text']}")
                            return content_item['text']
                        elif 'output_text' in content_item:
                            return content_item['output_text']
            # 如果没找到 message 类型，尝试取最后一个
            last_output = result['output'][-1]
            print(f"   ⚠️ 未找到 message 类型，尝试取最后一个元素")
            if 'content' in last_output and len(last_output['content']) > 0:
                content_item = last_output['content'][0]
                if 'text' in content_item:
                    return content_item['text']
                elif 'output_text' in content_item:
                    return content_item['output_text']
        
        # 兼容 OpenAI 格式
        if 'choices' in result and len(result['choices']) > 0:
            if 'message' in result['choices'][0]:
                return result['choices'][0]['message']['content']
        
        # 如果都找不到，打印完整响应
        print(f"❌ [call_llm] 无法从响应中提取文本")
        print(f"📄 完整响应: {json.dumps(result, ensure_ascii=False, indent=2)}")
        raise Exception(f"无法从响应中提取文本，响应结构: {result.keys()}")
        
    except requests.exceptions.Timeout:
        raise Exception("LLM 请求超时，请稍后重试")
    except Exception as e:
        raise Exception(f"LLM 调用失败: {str(e)}")

def call_llm_with_image(image_path, prompt, **kwargs):
    """
    带图片的 LLM 调用（复用现有的图片处理逻辑）
    用于需要看图识别的场景（除了电表识别外，如识别设备等）
    """
    config = get_llm_config_from_db()
    
    if not config['api_key']:
        raise ValueError("LLM API Key 未配置")
    
    # 使用现有的图片处理函数
    if is_http_link(image_path):
        img_uri = image_path
    else:
        try:
            img_uri = local_file_to_data_uri(image_path)
        except Exception as e:
            raise Exception(f"图片处理失败：{str(e)}")
    
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": config['model'],
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_image", "image_url": img_uri},
                    {"type": "input_text", "text": prompt}
                ]
            }
        ],
        "temperature": kwargs.get('temperature', config['temperature']),
    }
    
    retry_strategy = Retry(
        total=MAX_RETRY,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504]
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry_strategy))
    session.mount("http://", HTTPAdapter(max_retries=retry_strategy))
    
    try:
        resp = session.post(
            config['api_base'],
            headers=headers,
            json=payload,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)
        )
        
        if resp.status_code != 200:
            raise Exception(f"HTTP {resp.status_code}: {resp.text}")
        
        result = resp.json()
        return result['output'][0]['content'][0]['text']
        
    except Exception as e:
        raise Exception(f"LLM 调用失败: {str(e)}")