from ..errors import AppError
from ..logger import noop_log
from ..util.dates import compute_deletion_date, utcnow

PL01_SUBJECT = 'Thông báo thu hồi tài khoản email sinh viên (PL.01)'


    return '\n'.join([
        f'Kính gửi bạn {full_name},', '',
        'Phòng Công nghệ thông tin và Truyền thông',
    ])


class NotificationService:
    def __init__(self, repos, mailer, work_records, clock=utcnow, log=noop_log):
        self.repos, self.mailer, self.work_records, self.clock, self.log = repos, mailer, work_records, clock, log

    def send_notices(self, job):
        """
        Mỗi tài khoản có một Notification SENT hoặc FAILED. SENT: tài khoản -> PENDING_DELETION, noticeSentAt = sentAt
        (ngày xóa = +30 ngày do CSDL sinh). FAILED: trạng thái tài khoản không đổi, chưa đặt ngày xóa.
        Thư đã SENT không bao giờ gửi lần hai (lũy đẳng, cũng là cơ chế "gửi lại thư lỗi").
        """
        batch = self.repos.get_batch(job['batchId'])
        if not batch or batch['processType'] != 'REVOKE' or batch['status'] not in ('NOTICE_PENDING', 'NOTICE_SENT'):
            raise AppError('E-STATE')
        batch_id = batch['batchId']
        record_id = self.work_records.ensure_record(batch_id)
        rows = self.repos.all_rows(batch_id)
        todo = []
        for r in rows:
            acc = self.repos.find_account_by_address(r['emailAddress'])
                todo.append((r, acc))
        job['failed'] = 0
        for row, acc in todo:
            sent_at = self.clock()
            ok, note = True, None
            else:
                try:
                except Exception as e:
                    ok, note = False, f'E-SEND: {e}'[:250]
                    self.log('warn', {'event': 'notice_failed', 'batchId': batch_id, 'jobId': job['jobId'], 'reason': str(e)})

            def tx_fn(tx, row=row, acc=acc, ok=ok, note=note, sent_at=sent_at):
                tx.save_notification({'batchId': batch_id, 'emailId': acc['emailId'], 'status': 'SENT' if ok else 'FAILED', 'sentAt': sent_at if ok else None, 'lastError': note})
                if ok:
                    tx.update_account(acc['emailId'], {'status': 'PENDING_DELETION', 'noticeSentAt': sent_at})
                tx.set_row_result(batch_id, row['rowNo'], 'SUCCESS' if ok else 'FAILED', note)
                tx.insert_details(record_id, [{'studentId': acc['studentId'], 'emailId': acc['emailId'], 'action': 'NOTICE_SENT',
                                               'result': 'SUCCESS' if ok else 'FAILED', 'note': note, 'actionAt': sent_at}])

            self.repos.transaction(tx_fn)
            job['succeeded' if ok else 'failed'] += 1
            self.repos.update_job(job['jobId'], {'succeeded': job['succeeded'], 'failed': job['failed']})
        self.repos.update_batch(batch_id, {'status': 'NOTICE_SENT'})
