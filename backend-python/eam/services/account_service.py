from ..errors import AppError
from ..logger import noop_log
from ..util.dates import utcnow
from ..util.vn import generate_address


def _reason(code, msg):
    return f'{code}: {msg}'[:250]


class AccountService:
    def __init__(self, repos, gateway, work_records, clock=utcnow, log=noop_log):
        self.repos, self.gateway, self.work_records, self.clock, self.log = repos, gateway, work_records, clock, log

    def _finish_row(self, job, batch_id, record_id, row, outcome):
        ok = outcome['ok']

        def tx_fn(tx):
            tx.set_row_result(batch_id, row['rowNo'], 'SUCCESS' if ok else 'FAILED', None if ok else outcome.get('note'))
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
            except Exception as e:
                outcome = {'ok': False, 'studentId': row['studentId'], 'action': 'CREATED' if expected_type == 'CREATE' else 'PRESERVED',
                           'note': _reason(getattr(e, 'code', None) or 'E-INTERNAL', str(e))}
                self.log('warn', {'event': 'row_failed', 'batchId': batch['batchId'], 'jobId': job['jobId'], 'row': row['rowNo'], 'reason': outcome['note']})
        self.repos.update_batch(batch['batchId'], {'status': 'COMPLETED'})

    def create_and_activate(self, job):
        def taken(addr):
            return bool(self.repos.find_account_by_address(addr))

        def per_row(row, batch):
            sid = row['studentId']
            live = self.repos.find_live_account_by_student(sid)
            if live:
                return {'ok': False, 'studentId': sid, 'action': 'CREATED', 'note': _reason('E-EXISTS', f'Sinh viên {sid} đã có tài khoản {live["emailAddress"]}.')}
            if not self.repos.find_student(sid):
                self.repos.insert_student({'studentId': sid, 'cccd': row['cccd'], 'fullName': row['fullName'], 'academicYear': row['academicYear'], 'phone': row['phone'] or None})
            address = generate_address(row['fullName'], row['academicYear'], taken)
                return {'ok': False, 'studentId': sid, 'action': 'CREATED', 'note': _reason('E-ROW', 'Không sinh được địa chỉ email từ họ tên.')}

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
            self.gateway.preserve_account(acc['emailAddress'])

        return self._run(job, 'PRESERVE', per_row)

    def search(self, filter):
        return self.repos.search_accounts(filter)

    def detail(self, email_id):
        acc = self.repos.get_account(email_id)
        if not acc:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy tài khoản.')
        return {**acc, 'history': self.repos.list_details_by_email(email_id)}
