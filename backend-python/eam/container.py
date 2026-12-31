"""Composition root: nối các phụ thuộc (repos, gateway, mailer) vào Service qua constructor (DIP)."""
from types import SimpleNamespace

from .logger import noop_log
from .services.account_service import AccountService
from .services.auth_service import AuthService
from .services.dashboard_service import DashboardService
from .services.deletion_scheduler import DeletionScheduler
from .services.import_service import ImportService
from .services.job_service import JobService, JobWorker
from .services.notification_service import NotificationService
from .services.revocation_service import RevocationService
from .services.staff_service import StaffService
from .services.work_record_service import WorkRecordService
from .util.dates import utcnow


def build_services(repos, gateway, mailer, config, clock=utcnow, log=noop_log):
    work_records = WorkRecordService(repos, clock)
    auth = AuthService(repos)
    staff = StaffService(repos)
    imports = ImportService(repos, config, clock)
    accounts = AccountService(repos, gateway, work_records, clock, log)
    notifications = NotificationService(repos, mailer, work_records, clock, log)
    revocations = RevocationService(repos)
    deletion = DeletionScheduler(repos, gateway, work_records, clock, log)
    dashboard = DashboardService(repos, clock)
    jobs = JobService(repos, accounts, notifications, deletion, log, clock)
    worker = JobWorker(repos, jobs, poll_ms=config.worker_poll_ms, log=log)
    return SimpleNamespace(auth=auth, staff=staff, imports=imports, accounts=accounts, notifications=notifications, revocations=revocations,
                           deletion=deletion, work_records=work_records, dashboard=dashboard, jobs=jobs, worker=worker, repos=repos, config=config)
