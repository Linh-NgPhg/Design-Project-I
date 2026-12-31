"""Chạy webmail mô phỏng:  python -m webmail_sim   ->  http://localhost:8081
Biến môi trường: WEBMAIL_PORT (8081), WEBMAIL_DB (storage/webmail.sqlite3), SCHOOL_API_TOKEN, WEBMAIL_SECRET, WEBMAIL_RESET=1 (xóa dữ liệu cũ).
"""
import os
from pathlib import Path

from waitress import serve

from eam.logger import ensure_utf8_stdout, log

from .app import create_app
from .store import MailStore

DEFAULT_TOKEN = 'dev-school-token'


def build(db_path=None, reset=False):
    path = Path(db_path or os.environ.get('WEBMAIL_DB') or Path.cwd() / 'storage' / 'webmail.sqlite3')
    if reset and path.exists():
        path.unlink()
    return create_app(MailStore(path), os.environ.get('SCHOOL_API_TOKEN') or DEFAULT_TOKEN, os.environ.get('WEBMAIL_SECRET'))


def main():
    ensure_utf8_stdout()
    port = int(os.environ.get('WEBMAIL_PORT') or 8081)
    app = build(reset=os.environ.get('WEBMAIL_RESET') == '1')
    log('info', {'event': 'webmail_started', 'url': f'http://localhost:{port}'})
    serve(app, host='0.0.0.0', port=port, threads=4)


if __name__ == '__main__':
    main()
