"""Chạy thử toàn bộ hệ thống KHÔNG cần MySQL: dữ liệu website quản lý nằm trong bộ nhớ, kèm webmail sinh viên mô phỏng.
  python -m scripts.dev_memory
    http://localhost:8080  website quản lý  (đăng nhập: canbo@daihocyhanoi.edu.vn / Passw0rd!)
    http://localhost:8081  webmail sinh viên mô phỏng (đóng vai hệ thống email của Trường)
Website quản lý gọi webmail qua Admin API (EMAIL_MODE=school) đúng như khi nối hệ thống thật; dữ liệu cả hai làm mới mỗi lần chạy.
"""
import dataclasses
import os
import tempfile
import threading
from pathlib import Path

from waitress import serve

from eam.app import create_app
from eam.config import load
from eam.container import build_services
from eam.integration.adapter_factory import create_gateway, create_mail_sender
from eam.logger import log
from eam.repositories.memory_repos import MemoryRepos
from webmail_sim.__main__ import DEFAULT_TOKEN
from webmail_sim.__main__ import build as build_webmail


def main():
    base = load()
    webmail_port = int(os.environ.get('WEBMAIL_PORT') or 8081)
    token = base.school.api_token or DEFAULT_TOKEN
    config = dataclasses.replace(base, email_mode='school', worker_poll_ms=500,
                                 school=dataclasses.replace(base.school, api_url=f'http://127.0.0.1:{webmail_port}/admin-api', api_token=token),
                                 smtp=dataclasses.replace(base.smtp, host=''))
    os.environ['SCHOOL_API_TOKEN'] = token
    webmail = build_webmail(Path(tempfile.gettempdir()) / f'eam-webmail-dev-{webmail_port}.sqlite3', reset=True)
    threading.Thread(target=serve, args=(webmail,), kwargs={'host': '0.0.0.0', 'port': webmail_port, 'threads': 4}, daemon=True).start()

    repos = MemoryRepos()
    services = build_services(repos, create_gateway(config), create_mail_sender(config), config, log=log)
    repos.create_staff({'email': 'canbo@daihocyhanoi.edu.vn', 'passwordHash': services.auth.hash('Passw0rd!'), 'fullName': 'Cán bộ Demo', 'isAdmin': True})
    services.worker.start()
    log('info', {'event': 'dev_memory_started', 'url': f'http://localhost:{config.port}', 'webmail': f'http://localhost:{webmail_port}'})
    serve(create_app(services, log=log), host='0.0.0.0', port=config.port, threads=8)


if __name__ == '__main__':
    main()
