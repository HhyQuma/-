# config.py
import os


class Config:
    SECRET_KEY = 'your-secret-key-change-it'
    # 注意：末尾添加了 ?charset=utf8mb4 以支持 Emoji 等 4 字节字符
    SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:123456@localhost/campus_market_db?charset=utf8mb4'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- 新增配置 ---
    # 图片保存的基础路径：在 static 文件夹下的 uploads 目录
    UPLOAD_FOLDER = os.path.join(os.getcwd(), 'static', 'uploads')
    # 允许上传的文件类型
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
    # 限制上传文件大小 (例如最大 16MB)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024