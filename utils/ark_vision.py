import os
import requests
import json

from config import (
    ARK_API_KEY,
    ARK_API_ENDPOINT,
    DEFAULT_MODEL_ID,
    REQUEST_TIMEOUT
)

# 从系统环境变量读取密钥，无需硬编码
ARK_API_KEY = os.getenv("ARK_API_KEY")
if not ARK_API_KEY:
    raise Exception("未读取到环境变量 ARK_API_KEY，请先配置 export ARK_API_KEY='你的密钥'")

API_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"
MODEL_ID = "ep-20261013162131-bcqbj"

def ark_vision_chat(image_url: str, user_text: str, model_id: str = None):
    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model_id if model_id else MODEL_ID,
        "input": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_image",
                        "image_url": image_url
                    },
                    {
                        "type": "input_text",
                        "text": user_text
                    }
                ]
            }
        ]
    }
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=90)
    return resp.json(), resp.status_code

# if __name__ == "__main__":
#     img = "https://ark-project.tos-cn-beijing.volces.com/doc_image/ark_demo_img_1.png"
#     question = "你看见了什么？"
#     result, code = ark_vision_chat(img, question)
#     print(f"状态码：{code}")
#     print(json.dumps(result, ensure_ascii=False, indent=2))