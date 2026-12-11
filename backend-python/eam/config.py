"""Cấu hình ứng dụng đọc từ biến môi trường."""
import os
from dataclasses import dataclass

# Quy tắc nghiệp vụ đặt thành hằng số có tên, chỉ định nghĩa một nơi (DRY).
NOTICE_TO_DELETION_DAYS = 30  # SR-F04
RETENTION_YEARS = 5  # DR-04
EMAIL_DOMAIN = '@daihocyhanoi.edu.vn'


@dataclass
class DbConfig:
    host: str
    port: int
    user: str
    password: str
    database: str


@dataclass
class SmtpConfig:
    host: str
    port: int
    user: str
    password: str
    sender: str


@dataclass
class SchoolConfig:
    api_url: str
    api_token: str


@dataclass
class Config:
    port: int
    email_mode: str  # mock | school
    session_secret: str
    max_upload_bytes: int
    file_storage_path: str
    preview_page_size: int
    db: DbConfig
    smtp: SmtpConfig
    school: SchoolConfig
    worker_poll_ms: int
    deletion_cron: str  # 01:00 hằng ngày


def load(env=None) -> Config:
    env = os.environ if env is None else env

    def get(key, default):
        value = env.get(key)
        return value if value else default

    return Config(
        port=int(get('PORT', 8080)),
        email_mode=get('EMAIL_MODE', 'mock'),
        session_secret=get('SESSION_SECRET', 'dev-only-secret-change-me'),
        max_upload_bytes=int(get('MAX_UPLOAD_BYTES', 5 * 1024 * 1024)),
        file_storage_path=get('FILE_STORAGE_PATH', os.path.join(os.getcwd(), 'storage')),
        preview_page_size=50,
        db=DbConfig(
            host=get('DB_HOST', 'localhost'),
            port=int(get('DB_PORT', 3306)),
            user=get('DB_USER', 'root'),
            password=get('DB_PASSWORD', ''),
            database=get('DB_NAME', 'email_mgmt'),
        ),
        smtp=SmtpConfig(
            host=get('SMTP_HOST', ''),
            port=int(get('SMTP_PORT', 587)),
            user=get('SMTP_USER', ''),
            password=get('SMTP_PASS', ''),
            sender=get('SMTP_FROM', 'no-reply@daihocyhanoi.edu.vn'),
        ),
        school=SchoolConfig(api_url=get('SCHOOL_API_URL', ''), api_token=get('SCHOOL_API_TOKEN', '')),
        worker_poll_ms=int(get('WORKER_POLL_MS', 2000)),
        deletion_cron=get('DELETION_CRON', '0 1 * * *'),
    )
