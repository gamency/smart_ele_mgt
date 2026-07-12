import os
from sqlalchemy.pool import NullPool  # ← 加这一行

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'electric_meter.db')
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')

ARK_API_KEY = os.getenv("ARK_API_KEY")
if not ARK_API_KEY:
    raise RuntimeError("未检测到环境变量 ARK_API_KEY，请执行 export ARK_API_KEY='你的密钥'")

# 方舟接口地址
ARK_API_ENDPOINT = "https://ark.cn-beijing.volces.com/api/v3/responses"

# 默认模型ID，可在此直接修改，也可接口传参覆盖
DEFAULT_MODEL_ID = "ep-20260711123612-g6s9c"

# 请求超时时间（秒）
REQUEST_TIMEOUT = 90
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 600
LLM_PROCESS_TIMEOUT = 600
# 最大重试次数
MAX_RETRY = 2
# 图片最大体积 KB
MAX_IMG_KB = 4096
# 审计日志文件路径
LOG_FILE = "meter_rec_log.jsonl"


class Config:
    SQLALCHEMY_DATABASE_URI = f'sqlite:///{DB_PATH}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = 'electric-meter-secret-key-2026'
    TEMPLATES_AUTO_RELOAD = True
    SEND_FILE_MAX_AGE_DEFAULT = 0
    
    # 新增：禁用连接池 + 允许跨线程（SQLite 多线程环境必需）
    SQLALCHEMY_ENGINE_OPTIONS = {
        'poolclass': NullPool,
        'connect_args': {'check_same_thread': False}
    }
