"""Log JSON có cấu trúc, một dòng một sự kiện; không bao giờ ghi CCCD hay mật khẩu."""
import json
import sys

from . import correlation
from .util.dates import iso, utcnow


def ensure_utf8_stdout():
    """Console Windows mặc định không phải UTF-8: chuyển stdout/stderr sang UTF-8 để in tiếng Việt không lỗi."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')


ensure_utf8_stdout()


def log(level, fields):
    entry = {'ts': iso(utcnow()), 'level': level.upper(), **fields}
    cid = correlation.get()
    if cid and 'correlationId' not in entry:
        entry['correlationId'] = cid  # mã tương quan của yêu cầu hoặc job đang xử lý
    sys.stdout.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
    sys.stdout.flush()


def noop_log(level, fields):
    pass
