"""Worker: xử lý hàng đợi job và chạy bộ lập lịch xóa tài khoản đến hạn (01:00 hằng ngày, chạy bù khi bỏ lỡ).
Chạy: python -m eam.worker
"""
import time

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import load
from .container import build_services
from .db import create_pool
from .integration.adapter_factory import create_gateway, create_mail_sender
from .logger import log
from .repositories.mysql_repos import MySqlRepos
from .util.dates import VN_TZ


def deletion_trigger(config):
    """01:00 hằng ngày theo giờ Việt Nam, không phụ thuộc múi giờ của máy chủ (container Docker chạy giờ UTC)."""
    return CronTrigger.from_crontab(config.deletion_cron, timezone=VN_TZ)


def wait_for_lease(repos, poll_ms):
    """Đợi tới khi là worker duy nhất (worker khác có thể đang chạy hoặc MySQL chưa sẵn sàng)."""
    while True:
        try:
            if repos.acquire_worker_lease():
                return
        except Exception as e:
            log('warn', {'event': 'worker_lease_error', 'reason': str(e)})
        time.sleep(poll_ms / 1000)


def main():
    config = load()
    repos = MySqlRepos(create_pool(config.db))
    services = build_services(repos, create_gateway(config), create_mail_sender(config), config, log=log)
    wait_for_lease(repos, config.worker_poll_ms)

    def run_deletion(event):
        try:
            if not repos.acquire_worker_lease():
                return
            log('info', {'event': event, **services.deletion.run_daily()})
        except Exception as e:
            log('error', {'event': 'deletion_error', 'reason': str(e)})

    run_deletion('deletion_catchup')  # xong mới nhận job, để không xóa song song với một job xóa dang dở
    services.worker.start()
    scheduler = BlockingScheduler(timezone=VN_TZ)
    scheduler.add_job(run_deletion, deletion_trigger(config), args=['deletion_run'])
    log('info', {'event': 'worker_started', 'emailMode': config.email_mode})
    scheduler.start()


if __name__ == '__main__':
    main()
