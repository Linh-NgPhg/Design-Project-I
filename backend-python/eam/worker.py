"""Worker: xử lý hàng đợi job và chạy bộ lập lịch xóa tài khoản đến hạn (01:00 hằng ngày, chạy bù khi bỏ lỡ).
Chạy: python -m eam.worker
"""
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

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

    def run_deletion(event):
        try:
            log('info', {'event': event, **services.deletion.run_daily()})
        except Exception as e:
            log('error', {'event': 'deletion_error', 'reason': str(e)})

    log('info', {'event': 'worker_started', 'emailMode': config.email_mode})
    scheduler.start()


if __name__ == '__main__':
    main()
