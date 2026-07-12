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

# 假设 config.py 中有这些配置项，如果没有请自行定义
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
    # 如果 config 中没有，使用默认值（测试用）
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
        raw_text: str
        input_tokens: int
        output_tokens: int
        total_tokens: int
        cost_second: float
        error: str 或 None
        raw_response: dict
    """
    print("send to llm")
    prompt = """识别电能表屏幕读数，只输出最终小数数字，禁止任何文字、单位、公式、解释、换行、空格。"""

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
            'input_tokens': 0,
            'output_tokens': 0,
            'total_tokens': 0,
            'cost_second': cost_sec,
            'error': str(e),
            'raw_response': None
        }


# # ====================== 测试入口 ======================
# if __name__ == "__main__":
#     image_file = "./test.jpg"
#     result = ark_meter_recognize(image_file)
#     print(json.dumps(result, ensure_ascii=False, indent=2))