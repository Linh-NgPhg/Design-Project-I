from .. import metrics
from ..util.dates import utcnow, ymd

STATUSES = ('ACTIVE', 'PRESERVED', 'PENDING_DELETION', 'DELETED')


class DashboardService:
    """Màn hình Tổng quan: thống kê tài khoản, tác vụ đang chạy, cảnh báo xóa lỗi (E-DELETE), lịch sử gần đây."""

    def __init__(self, repos, clock=utcnow):
        self.repos = repos
        self.clock = clock

    def overview(self):
        today = ymd(self.clock())
        counts = self.repos.count_accounts_by_status()
        overdue = [{'emailId': a['emailId'], 'emailAddress': a['emailAddress'], 'scheduledDeletionDate': a['scheduledDeletionDate']}
                   for a in self.repos.list_due(today) if a['scheduledDeletionDate'] and a['scheduledDeletionDate'] < today]
        warning = None
        if overdue:
            warning = {'code': 'E-DELETE', 'count': len(overdue),
                       'message': f'{len(overdue)} tài khoản đến hạn chưa xóa được do lỗi hệ thống email. Hệ thống sẽ tự thử lại lúc 01:00 ngày mai; xem danh sách tại mục Thu hồi.'}
        return {
            'accountsByStatus': {s: counts.get(s, 0) for s in STATUSES},
            'activeJobs': [{k: j[k] for k in ('jobId', 'jobType', 'status', 'total', 'succeeded', 'failed')} for j in self.repos.list_active_jobs()],
            'deleteWarning': warning,
            'overdue': overdue[:20],
            'recentBatches': self.repos.list_batches()[:8],
        }

    def metrics_text(self):
        return metrics.render({'jobCounts': self.repos.job_counts(), 'noticeCounts': self.repos.notice_counts(),
                               'accountsByStatus': self.repos.count_accounts_by_status()})
