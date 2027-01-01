from ..errors import AppError
from ..integration.email_system_gateway import AddressTaken
from ..logger import noop_log
from ..util.dates import utcnow
from ..util.vn import generate_address
from .row_validators import MAX_LEN, STATUS_VI


def _reason(code, msg):
    return f'{code}: {msg}'[:250]


class AccountService:
    def __init__(self, repos, gateway, work_records, clock=utcnow, log=noop_log):
        self.repos, self.gateway, self.work_records, self.clock, self.log = repos, gateway, work_records, clock, log

    def _finish_row(self, job, batch_id, record_id, row, outcome):
        # outcome: {ok, emailId, studentId, action, note, apply}. apply(tx) đổi tài khoản trong CÙNG giao dịch với kết quả dòng,
        # nên worker dừng đột ngột thì hoặc cả hai đã ghi, hoặc chưa ghi gì và dòng còn PENDING để chạy lại.
        ok = outcome['ok']
        student_id = outcome['studentId'] if outcome['studentId'] and self.repos.find_student(outcome['studentId']) else None

        def tx_fn(tx):
            email_id = outcome['apply'](tx) if ok else outcome.get('emailId')
            tx.set_row_result(batch_id, row['rowNo'], 'SUCCESS' if ok else 'FAILED', None if ok else outcome.get('note'))
            tx.insert_details(record_id, [{'studentId': student_id, 'emailId': email_id or None, 'action': outcome['action'],
                                           'result': 'SUCCESS' if ok else 'FAILED', 'note': None if ok else outcome.get('note'), 'actionAt': self.clock()}])

        self.repos.transaction(tx_fn)
        job['succeeded' if ok else 'failed'] += 1
        self.repos.update_job(job['jobId'], {'succeeded': job['succeeded'], 'failed': job['failed']})

    def _run(self, job, expected_type, per_row):
        batch = self.repos.get_batch(job['batchId'])
        if not batch or batch['processType'] != expected_type or batch['status'] not in ('CONFIRMED', 'COMPLETED'):
            raise AppError('E-STATE')
        record_id = self.work_records.ensure_record(batch['batchId'])
        rows = self.repos.all_rows(batch['batchId'])
        job['succeeded'] = sum(1 for r in rows if r['result'] == 'SUCCESS')
        job['failed'] = sum(1 for r in rows if r['result'] == 'FAILED')
        self.repos.update_job(job['jobId'], {'total': len(rows), 'succeeded': job['succeeded'], 'failed': job['failed']})
        for row in [r for r in rows if r['result'] == 'PENDING']:  # lũy đẳng: chạy lại chỉ xử lý các dòng chưa có kết quả
            try:
                self._finish_row(job, batch['batchId'], record_id, row, per_row(row, batch))
            except Exception as e:
                outcome = {'ok': False, 'studentId': row['studentId'], 'action': 'CREATED' if expected_type == 'CREATE' else 'PRESERVED',
                           'note': _reason(getattr(e, 'code', None) or 'E-INTERNAL', str(e))}
                self.log('warn', {'event': 'row_failed', 'batchId': batch['batchId'], 'jobId': job['jobId'], 'row': row['rowNo'], 'reason': outcome['note']})
                self._finish_row(job, batch['batchId'], record_id, row, outcome)
        self.repos.update_batch(batch['batchId'], {'status': 'COMPLETED'})

    def _open_mailbox(self, row, sid):
        """Sinh địa chỉ và tạo hộp thư; địa chỉ đã thuộc người khác ở website hoặc ở hệ thống email thì thử địa chỉ kế tiếp (DR-02)."""
        used = set()
        while True:
            address = generate_address(row['fullName'], row['academicYear'], lambda a: a in used or bool(self.repos.find_account_by_address(a)))
            if not address or len(address) > MAX_LEN['email']:
                return None
            try:
                # Mật khẩu ban đầu = mã sinh viên, hệ thống email bắt đổi ở lần đăng nhập đầu; website không lưu mật khẩu (DR-07)
                self.gateway.create_account(address, row['fullName'], sid, sid)  # gọi hệ thống ngoài trước, ghi CSDL sau
                return address
            except AddressTaken:
                used.add(address)

    def create_and_activate(self, job):
        """Mỗi dòng có đúng một kết quả: tài khoản ACTIVE mới hoặc dòng FAILED kèm lý do (QS-04).
        Mật khẩu ban đầu là mã sinh viên, được gửi sang hệ thống email (bắt đổi ở lần đăng nhập đầu); website không lưu mật khẩu này."""
        def per_row(row, batch):
            sid = row['studentId']
            live = self.repos.find_live_account_by_student(sid)
            if live:
                return {'ok': False, 'studentId': sid, 'action': 'CREATED', 'note': _reason('E-EXISTS', f'Sinh viên {sid} đã có tài khoản {live["emailAddress"]}.')}
            owner = self.repos.find_student_by_cccd(row['cccd'])
            if owner and owner['studentId'] != sid:  # CCCD vừa được một đợt khác đăng ký sau khi xem trước
                return {'ok': False, 'studentId': sid, 'action': 'CREATED',
                        'note': _reason('E-DUP', f'Sinh viên {sid} ({row["fullName"][:60]}): CCCD {row["cccd"]} đã thuộc sinh viên {owner["studentId"]}.')}
            info = {'cccd': row['cccd'], 'fullName': row['fullName'], 'academicYear': row['academicYear'], 'phone': row['phone'] or None}
            if self.repos.find_student(sid):
                self.repos.update_student(sid, info)  # lần tạo trước bị lỗi hoặc tài khoản cũ đã xóa: lấy thông tin của danh sách mới nhất
            else:
                self.repos.insert_student({'studentId': sid, **info})
            address = self._open_mailbox(row, sid)
            if not address:
                return {'ok': False, 'studentId': sid, 'action': 'CREATED', 'note': _reason('E-ROW', 'Không sinh được địa chỉ email từ họ tên.')}

            def apply(tx):
                return tx.insert_account({'studentId': sid, 'emailAddress': address, 'status': 'ACTIVE', 'activatedAt': self.clock()})

            return {'ok': True, 'studentId': sid, 'action': 'CREATED', 'apply': apply}

        return self._run(job, 'CREATE', per_row)

    def preserve(self, job):
        """Tài khoản ACTIVE trong danh sách chuyển PRESERVED; dòng không hợp lệ ghi FAILED kèm lý do."""
        def per_row(row, batch):
            acc = self.repos.find_account_by_address(row['emailAddress'])
            base = {'studentId': acc['studentId'] if acc else row['studentId'], 'emailId': acc['emailId'] if acc else None, 'action': 'PRESERVED'}
            if not acc:
                return {**base, 'ok': False, 'studentId': row['studentId'],
                        'note': _reason('E-NOT-FOUND', f'Không tìm thấy tài khoản {row["emailAddress"]} (dòng {row["rowNo"]}).')}
            if acc['status'] != 'ACTIVE':
                return {**base, 'ok': False,
                        'note': _reason('E-STATE', f'Tài khoản {acc["emailAddress"]} đang ở trạng thái {STATUS_VI[acc["status"]]} nên không thể bảo lưu.')}
            self.gateway.preserve_account(acc['emailAddress'])

            def apply(tx):
                tx.update_account(acc['emailId'], {'status': 'PRESERVED'})
                return acc['emailId']

            return {**base, 'ok': True, 'apply': apply}

        return self._run(job, 'PRESERVE', per_row)

    def initial_credentials(self, batch_id):
        batch = self.repos.get_batch(batch_id)
        if not batch or batch['processType'] != 'CREATE':
            raise AppError('E-NOT-FOUND', 'Không tìm thấy lô khởi tạo.')
        return [{**a, 'initialPassword': a['studentId']} for a in self.repos.list_created_accounts(batch_id)]

    def search(self, filter):
        return self.repos.search_accounts(filter)

    def detail(self, email_id):
        acc = self.repos.get_account(email_id)
        if not acc:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy tài khoản.')
        return {**acc, 'history': self.repos.list_details_by_email(email_id)}
