from ..logger import noop_log
from ..util.dates import utcnow, ymd


class DeletionScheduler:
    def __init__(self, repos, gateway, work_records, clock=utcnow, log=noop_log):
        self.repos, self.gateway, self.work_records, self.clock, self.log = repos, gateway, work_records, clock, log

    def run_daily(self, today=None, existing_job=None):
        """
        Xóa mọi tài khoản PENDING_DELETION có ngày dự kiến xóa <= today (quét theo "<= hôm nay" để chạy bù khi bỏ lỡ ngày).
        Lũy đẳng: chạy lại không xóa thêm. Lỗi hệ thống email: giữ PENDING_DELETION, thử lại ở lần quét sau (R-02).
        """
        today = today or ymd(self.clock())
        due = self.repos.list_due(today)
        if not due and not existing_job:
            return {'total': 0, 'succeeded': 0, 'failed': 0}
        # Job tạo thẳng ở trạng thái RUNNING để JobWorker không nhận trùng; existing_job là job dang dở được chạy tiếp.
        job_id = existing_job['jobId'] if existing_job else self.repos.insert_job({'jobType': 'DELETE_ACCOUNTS', 'total': len(due), 'status': 'RUNNING'})
        succeeded, failed = (existing_job or {}).get('succeeded') or 0, 0
        total = succeeded + len(due)  # job chạy tiếp: tính cả phần đã xóa trước khi dừng
        self.repos.update_job(job_id, {'total': total, 'succeeded': succeeded, 'failed': 0, 'startedAt': self.clock()})
        for acc in due:
            try:
                self.gateway.delete_account(acc['emailAddress'])
                batch_id = self.repos.find_notice_batch_of_account(acc['emailId'])
                at = self.clock()

                def tx_fn(tx, acc=acc, batch_id=batch_id, at=at):
                    tx.update_account(acc['emailId'], {'status': 'DELETED', 'deletedAt': at})
                    if batch_id:
                        record_id = self.work_records.ensure_record(batch_id, tx)
                        tx.insert_details(record_id, [{'studentId': acc['studentId'], 'emailId': acc['emailId'], 'action': 'DELETED', 'result': 'SUCCESS', 'actionAt': at}])

                self.repos.transaction(tx_fn)
                if batch_id and self.repos.count_pending_deletion_for_batch(batch_id) == 0:
                    self.repos.update_batch(batch_id, {'status': 'COMPLETED'})
                succeeded += 1
            except Exception as e:
                failed += 1
                self.log('warn', {'event': 'delete_failed', 'emailId': acc['emailId'], 'reason': str(e)})
            self.repos.update_job(job_id, {'succeeded': succeeded, 'failed': failed})
        self.repos.update_job(job_id, {'status': 'DONE', 'finishedAt': self.clock()})
        return {'jobId': job_id, 'total': total, 'succeeded': succeeded, 'failed': failed}
