import base64
import os
import json
from typing import Dict, Any
from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.ocr.v20181119 import ocr_client, models
# from config import TENCENT_OCR_SECRET_ID, TENCENT_OCR_SECRET_KEY, TENCENT_CLOUD_REGION


def _get_ocr_client():
    # 校验密钥是否配置
    # if not TENCENT_OCR_SECRET_ID or not TENCENT_OCR_SECRET_KEY:
    #     raise RuntimeError("未配置腾讯云OCR密钥，请设置环境变量 TENCENT_OCR_SECRET_ID / TENCENT_OCR_SECRET_KEY")

    cred = credential.Credential(os.getenv("TENCENTCLOUD_SECRET_ID"), os.getenv("TENCENTCLOUD_SECRET_KEY"))
    # cred = credential.Credential(TENCENT_OCR_SECRET_ID, TENCENT_OCR_SECRET_KEY)
    http_profile = HttpProfile()
    http_profile.endpoint = "ocr.tencentcloudapi.com"
    http_profile.reqTimeout = 60
    client_profile = ClientProfile()
    client_profile.httpProfile = http_profile
    return ocr_client.OcrClient(cred, "", client_profile)


def scan_meter_image(img_file_path: str) -> Dict[str, Any]:
    """
    传入本地图片路径，自动base64编码调用高精度OCR
    :param img_file_path: 图片本地路径
    :return: {success, text, nums, error}
    """
    # 读取图片转base64
    try:
        with open(img_file_path, "rb") as f:
            img_bin = f.read()
        img_base64 = base64.b64encode(img_bin).decode("utf-8")
    except Exception as e:
        return {
            "success": False,
            "text": "",
            "nums": [],
            "error": f"图片读取失败：{str(e)}"
        }

    # 调用OCR接口
    try:
        client = _get_ocr_client()
        req = models.GeneralAccurateOCRRequest()
        params = {"ImageBase64": img_base64}
        req.from_json_string(json.dumps(params))
        resp = client.GeneralAccurateOCR(req)
        resp_data = resp.to_json_string()
    except RuntimeError as e:
        return {
            "success": False,
            "text": "",
            "nums": [],
            "error": str(e)
        }
    except Exception as e:
        return {
            "success": False,
            "text": "",
            "nums": [],
            "error": f"OCR接口调用异常：{str(e)}"
        }

    # 解析OCR原始结果 + 清洗数字、过滤无效小数点
    # 解析OCR原始结果 + 清洗数字、过滤无效小数点
    res_json = json.loads(resp_data)
    full_text = ""
    raw_num_list = []
    detections = res_json.get("TextDetections", [])

    for item in detections:
        txt = item["DetectedText"]
        full_text += txt + " "
        # 只保留数字和小数点
        num_str = "".join([c for c in txt if c.isdigit() or c == "."])
        # 过滤空字符串、只有小数点的无效数据
        if num_str and num_str != ".":
            raw_num_list.append(num_str)

    # --------------------------
    # 电表专用数值规整逻辑（适配机械滚轮表+液晶电子表）
    # --------------------------
    final_read = ""
    if raw_num_list:
        # 内部清理单段数字多余小数点工具函数
        def clean_single_num(s: str) -> str:
            dot_count = s.count(".")
            if dot_count > 1:
                parts = s.split(".")
                return f"{parts[0]}{''.join(parts[1:])}"
            return s

        # 优先处理单段完整数字（绝大多数场景）
        if len(raw_num_list) == 1:
            raw_str = clean_single_num(raw_num_list[0])
            # 液晶电子表：自带小数点，直接使用
            if "." in raw_str:
                final_read = raw_str
            # 机械滚轮表：无小数点，最后一位为小数
            else:
                if len(raw_str) >= 2:
                    int_part = raw_str[:-1]
                    dec_part = raw_str[-1]
                    final_read = f"{int_part}.{dec_part}"
                else:
                    final_read = raw_str
        # 兜底：整数、小数被识别成两段分开的数字
        else:
            int_clean = clean_single_num(raw_num_list[0])
            dec_clean = clean_single_num(raw_num_list[1])
            final_read = f"{int_clean}.{dec_clean}"

    return {
        "success": True,
        "text": full_text.strip(),
        "nums": raw_num_list,    # 原始清洗后的数字列表，供调试查看
        "meter_read": final_read,# 规整好的最终电表读数，直接使用
        "error": ""
    }