from ..errors import AppError
from ..logger import noop_log
from ..util.dates import compute_deletion_date, utcnow
from .row_validators import STATUS_VI

PL01_SUBJECT = 'Thông báo thu hồi tài khoản email sinh viên (PL.01)'
SEND_FAILED = 'E-SEND: Không gửi được thư PL.01 tới địa chỉ này. Kiểm tra dịch vụ gửi thư rồi bấm "Gửi lại thư lỗi".'

SENDABLE = ('ACTIVE', 'PRESERVED')  # chỉ các trạng thái này được chuyển sang PENDING_DELETION


def _dmy(day):
    return '/'.join(reversed(str(day).split('-')))


def render_pl01(full_name, email_address, deletion_date, decision=None):
    """Nội dung theo mẫu PL.01.CNTT&TT.09; số và ngày Quyết định chỉ có khi đợt thu hồi đính kèm Quyết định."""
    basis = f'Thực hiện Quyết định số {decision["decisionNo"]} ngày {_dmy(decision["issuedDate"])}, tài' if decision else 'Tài'
    return '\n'.join([
        f'Kính gửi bạn {full_name},', '',
        f'{basis} khoản email {email_address} của bạn sẽ được thu hồi theo quy định của Trường Đại học Y Hà Nội.',
        f'Tài khoản sẽ bị xóa vĩnh viễn vào ngày {_dmy(deletion_date)} (30 ngày kể từ ngày gửi thông báo này).',
        'Hãy sao lưu dữ liệu cần thiết sang địa chỉ thư khác hoặc máy tính cá nhân trước thời hạn trên.', '',
        'Cần hỗ trợ, vui lòng liên hệ Phòng Công nghệ thông tin và Truyền thông: Phòng 320, tầng 3, nhà A1; '
        'điện thoại 024 38523798 (máy lẻ 3198); email support@hmu.edu.vn.', '',
        'Phòng Công nghệ thông tin và Truyền thông',
    ])


class NotificationService:
    def __init__(self, repos, mailer, work_records, clock=utcnow, log=noop_log):
        self.repos, self.mailer, self.work_records, self.clock, self.log = repos, mailer, work_records, clock, log

    def _send_one(self, acc, sent_at, decision, job):
        """Gửi PL.01 cho một tài khoản; trả về None khi gửi được, ngược lại là lý do để báo cho cán bộ."""
        if acc['status'] == 'PENDING_DELETION':
            return f'E-STATE: Tài khoản {acc["emailAddress"]} đã được gửi PL.01 ở đợt khác; ngày xóa {_dmy(acc["scheduledDeletionDate"])} giữ nguyên.'
        if acc['status'] not in SENDABLE:
            return f'E-STATE: Tài khoản {acc["emailAddress"]} đang ở trạng thái {STATUS_VI[acc["status"]]}.'
        try:
            self.mailer.send(acc['emailAddress'], PL01_SUBJECT, render_pl01(acc['fullName'], acc['emailAddress'], compute_deletion_date(sent_at), decision))
        except Exception as e:  # nguyên nhân kỹ thuật chỉ ghi vào log
            self.log('warn', {'event': 'notice_failed', 'batchId': job['batchId'], 'jobId': job['jobId'], 'reason': str(e)})
            return SEND_FAILED
        return None

    def send_notices(self, job):
        """
        Mỗi tài khoản có một Notification SENT hoặc FAILED. SENT: tài khoản -> PENDING_DELETION, noticeSentAt = sentAt
        (ngày xóa = +30 ngày do CSDL sinh). FAILED: trạng thái tài khoản không đổi, chưa đặt ngày xóa.
        Thư đã SENT không bao giờ gửi lần hai (lũy đẳng, cũng là cơ chế "gửi lại thư lỗi").
        Tài khoản đã được thông báo ở đợt khác: không gửi thêm thư và không dời ngày xóa.
        """
        batch = self.repos.get_batch(job['batchId'])
        if not batch or batch['processType'] != 'REVOKE' or batch['status'] not in ('NOTICE_PENDING', 'NOTICE_SENT', 'COMPLETED'):
            raise AppError('E-STATE')
        batch_id = batch['batchId']
        record_id = self.work_records.ensure_record(batch_id)
        rows = self.repos.all_rows(batch_id)
        decision = self.repos.get_decision(batch['decisionId']) if batch['decisionId'] else None
        notices = {n['emailId']: n['status'] for n in self.repos.list_notifications(batch_id)}
        todo = []
        for r in rows:
            acc = self.repos.find_account_by_address(r['emailAddress'])
            before = notices.get(acc['emailId']) if acc else None
            if acc and (before is None or (before == 'FAILED' and acc['status'] in SENDABLE)):
                todo.append((r, acc))
        job['succeeded'] = job.get('succeeded') or 0  # khác 0 khi worker mới chạy tiếp tác vụ dang dở
        job['failed'] = 0
        self.repos.update_job(job['jobId'], {'total': job['succeeded'] + len(todo), 'succeeded': job['succeeded'], 'failed': 0})
        for row, acc in todo:
            sent_at = self.clock()
            note = self._send_one(acc, sent_at, decision, job)
            ok = note is None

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
        # Gửi lại thư lỗi khi các tài khoản khác của đợt đã xóa xong: đợt chỉ mở lại nếu có thêm tài khoản chờ xóa.
        if batch['status'] != 'COMPLETED' or self.repos.count_pending_deletion_for_batch(batch_id) > 0:
            self.repos.update_batch(batch_id, {'status': 'NOTICE_SENT'})
