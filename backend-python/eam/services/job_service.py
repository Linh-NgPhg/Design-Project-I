import threading

from .. import correlation
from ..errors import AppError
from ..logger import noop_log
from ..util.dates import utcnow


class JobService:
    def __init__(self, repos, accounts, notifications, deletion, log=noop_log, clock=utcnow):
        self.repos, self.accounts, self.notifications, self.deletion, self.log, self.clock = repos, accounts, notifications, deletion, log, clock

    def get(self, job_id):
        """Trạng thái, tổng số, thành công, thất bại và danh sách lỗi của một tác vụ nền."""
        job = self.repos.get_job(job_id)
        if not job:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy tác vụ.')
        errors, retryable = [], 0
        if job['batchId']:
            if job['jobType'] == 'SEND_NOTICES':
                errors = [{'emailId': n['emailId'], 'message': n['lastError']} for n in self.repos.list_notifications(job['batchId'], status='FAILED')]
                retryable = sum(1 for e in errors if not (e['message'] or '').startswith('E-STATE'))
            else:
                errors = [{'row': r['rowNo'], 'message': r['failReason']} for r in self.repos.all_rows(job['batchId']) if r['result'] == 'FAILED']
        partial = job['jobType'] == 'SEND_NOTICES' and job['status'] == 'DONE' and retryable > 0
        warning = {'code': 'E-SEND-PARTIAL',
                   'message': f'Đã gửi {job["succeeded"]}/{job["total"]} thông báo; {retryable} thư lỗi chưa được đặt lịch xóa. Mở chi tiết đợt thu hồi rồi bấm "Gửi lại thư lỗi".'} if partial else None
        return {**job, 'errors': errors, 'warning': warning}

    def run(self, job):
        handlers = {
            'CREATE_ACCOUNTS': self.accounts.create_and_activate,
            'PRESERVE_ACCOUNTS': self.accounts.preserve,
            'SEND_NOTICES': self.notifications.send_notices,
            'DELETE_ACCOUNTS': lambda j: self.deletion.run_daily(None, j),
        }
        token = correlation.set_id(job.get('correlationId') or correlation.new_id())  # cùng mã với yêu cầu API đã tạo job
        try:
            self.log('info', {'event': 'job_started', 'jobId': job['jobId'], 'jobType': job['jobType'], 'batchId': job.get('batchId')})
            handlers[job['jobType']](job)
            self.repos.update_job(job['jobId'], {'status': 'DONE', 'finishedAt': self.clock()})
            self.log('info', {'event': 'job_done', 'jobId': job['jobId']})
        except Exception as e:
            self.log('error', {'event': 'job_failed', 'jobId': job['jobId'], 'reason': str(e)})
            self.repos.update_job(job['jobId'], {'status': 'FAILED', 'finishedAt': self.clock()})
        finally:
            correlation.reset(token)


class JobWorker:
    """JobWorker: lấy job QUEUED từ hàng đợi (CSDL) và thực thi; chạy ở tiến trình riêng (eam/worker.py) hoặc luồng nền."""

    def __init__(self, repos, jobs, poll_ms=2000, log=noop_log):
        self.repos, self.jobs, self.poll_ms, self.log = repos, jobs, poll_ms, log
        self._stop = threading.Event()
        self._thread = None

    def run_once(self):
        job = self.repos.claim_next_job()
        if not job:
            return False
        self.jobs.run(job)
        return True

    def drain(self):
        while self.run_once():
            pass

    def tick(self):
        """Chỉ worker giữ khóa mới chạy tác vụ; lúc vừa nhận khóa, các job RUNNING của worker đã dừng được đưa lại hàng đợi (R-02)."""
        if self.repos.acquire_worker_lease():
            self.drain()

    def _loop(self):
        while not self._stop.wait(self.poll_ms / 1000):
            try:
                self.tick()
            except Exception as e:
                self.log('error', {'event': 'worker_error', 'reason': str(e)})

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name='job-worker', daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
