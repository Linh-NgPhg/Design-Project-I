"""API: python -m eam.server"""
import os

from waitress import serve

from .app import create_app
from .config import load
from .container import build_services
from .db import create_pool
from .integration.adapter_factory import create_gateway, create_mail_sender
from .logger import log
from .repositories.mysql_repos import MySqlRepos


def main():
    config = load()
    repos = MySqlRepos(create_pool(config.db))
    services = build_services(repos, create_gateway(config), create_mail_sender(config), config, log=log)
    app = create_app(services, log=log, secure_cookies=os.environ.get('COOKIE_SECURE') == 'true')
    if os.environ.get('RUN_WORKER_INLINE') == 'true':
        services.worker.start()
        log('info', {'event': 'worker_inline'})
    log('info', {'event': 'api_started', 'port': config.port, 'emailMode': config.email_mode})
    serve(app, host='0.0.0.0', port=config.port, threads=8)


if __name__ == '__main__':
    main()
