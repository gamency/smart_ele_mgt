import os
from sqlalchemy.pool import NullPool  # ← 加这一行

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'electric_meter.db')
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')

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
