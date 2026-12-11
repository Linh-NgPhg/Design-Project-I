import os
import re
import secrets
import time

from .. import metrics
from ..errors import AppError
from ..util.dates import utcnow
from ..util.excel import read_list

BATCH_TYPES = ['CREATE', 'PRESERVE', 'REVOKE']
JOB_OF = {'CREATE': 'CREATE_ACCOUNTS', 'PRESERVE': 'PRESERVE_ACCOUNTS'}


def _ext(name):
    return os.path.splitext(name or '')[1].lower()


def _is_pdf(f):
    return bool(f) and _ext(f.original_name) == '.pdf' and (f.content or b'')[:4] == b'%PDF'


class ImportService:
    def __init__(self, repos, config, clock=utcnow):
        self.repos = repos
        self.config = config
        self.clock = clock

    def _store(self, sub, file, ext):
        directory = os.path.join(self.config.file_storage_path, sub)
        os.makedirs(directory, exist_ok=True)
        p = os.path.join(directory, f'{int(time.time() * 1000)}-{secrets.token_hex(4)}{ext}')
        with open(p, 'wb') as fh:
            fh.write(file.content)
        return p

    def validate(self, staff, file, type_, decision=None, decision_no=None, decision_date=None, ip=None):
        """
        nếu type_ = PRESERVE thì decision là .pdf kèm số và ngày Quyết định.
        Hậu điều kiện: tạo ImportBatch VALIDATED, mỗi dòng có danh sách lỗi; không đổi Student và EmailAccount.
        """
        if not file:
            raise AppError('E-FILE-FORMAT')
        if _ext(file.original_name) not in EXCEL_EXTENSIONS:
        if file.size > self.config.max_upload_bytes:
            raise AppError('E-FILE-SIZE')
        if type_ not in BATCH_TYPES:
            raise AppError('E-TEMPLATE', 'Loại quy trình không hợp lệ (CREATE, PRESERVE hoặc REVOKE).')
        if type_ == 'PRESERVE' and not decision:
            raise AppError('E-DECISION')

        started = time.perf_counter()
        rows = read_list(file.content, type_)
        errors = validator_for(type_)(rows, self.repos)
        metrics.import_validate.observe(time.perf_counter() - started)
        source_path = self._store('imports', file, _ext(file.original_name))
        decision_path = self._store('decisions', decision, '.pdf') if decision else None

        def tx_fn(tx):
            decision_id = tx.insert_decision({'decisionNo': decision_no, 'issuedDate': decision_date, 'pdfPath': decision_path}) if decision else None
            batch_id = tx.insert_batch({'processType': type_, 'status': 'VALIDATED', 'sourceFilePath': source_path, 'decisionId': decision_id,
                                        'uploadedBy': staff['staffId'], 'uploadedAt': self.clock()})
            tx.insert_errors(batch_id, errors)
            tx.add_audit({'staffId': staff['staffId'], 'action': 'UPLOAD_BATCH', 'target': f'batch {batch_id}', 'ip': ip})
            return batch_id

        batch_id = self.repos.transaction(tx_fn)
        return self.preview(batch_id, page=1)

    def preview(self, batch_id, page=1, only_errors=False):
        """Bản xem trước phân trang; only_errors lọc các dòng lỗi (Bước 2)."""
        batch = self.repos.get_batch(batch_id)
        if not batch:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy đợt tải lên. Hãy tải lại danh sách.')
        size = self.config.preview_page_size
        page = max(1, page)
        total = self.repos.count_rows(batch_id)
        error_count = self.repos.count_error_rows(batch_id)
        rows = self.repos.list_rows(batch_id, offset=(page - 1) * size, limit=size, only_errors=only_errors)
        return {
            'batchId': batch_id, 'type': batch['processType'], 'status': batch['status'], 'total': total, 'valid': total - error_count,
            'errorCount': error_count, 'page': page, 'pageSize': size,
            'rows': [{'row': r['rowNo'], 'studentId': r['studentId'], 'cccd': r['cccd'], 'fullName': r['fullName'], 'academicYear': r['academicYear'],
                      'phone': r['phone'], 'email': r['emailAddress'], 'errors': [e['message'] for e in r['errors']], 'errorDetails': r['errors']}
                     for r in rows],
        }

    def confirm(self, batch_id, staff, ip=None):
        """
        Tiền điều kiện: batch.status = VALIDATED và errorCount = 0.
        CREATE, PRESERVE: batch -> CONFIRMED và tạo Job (cùng một giao dịch). REVOKE: batch -> NOTICE_PENDING.
        Danh sách không thể được xác nhận hai lần (status khác VALIDATED bị từ chối).
        """
        batch = self.repos.get_batch(batch_id)
        if not batch:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy đợt tải lên. Hãy tải lại danh sách.')
        if batch['status'] != 'VALIDATED':
            raise AppError('E-STATE', 'Danh sách này đã được xác nhận trước đó nên không thể xác nhận lần hai.')
        error_count = self.repos.count_error_rows(batch_id)
        if error_count > 0:
            raise AppError('E-ROW', f'Danh sách còn {error_count} dòng lỗi. Sửa tệp rồi tải lại trước khi xác nhận.')

        def tx_fn(tx):
            at = self.clock()
            if batch['processType'] == 'REVOKE':
                tx.update_batch(batch_id, {'status': 'NOTICE_PENDING', 'confirmedBy': staff['staffId'], 'confirmedAt': at})
                tx.add_audit({'staffId': staff['staffId'], 'action': 'CONFIRM_BATCH', 'target': f'batch {batch_id}', 'ip': ip})
                return {'status': 'NOTICE_PENDING'}
            tx.update_batch(batch_id, {'status': 'CONFIRMED', 'confirmedBy': staff['staffId'], 'confirmedAt': at})
            job_id = tx.insert_job({'batchId': batch_id, 'jobType': JOB_OF[batch['processType']], 'total': tx.count_rows(batch_id)})
            tx.add_audit({'staffId': staff['staffId'], 'action': 'CONFIRM_BATCH', 'target': f'batch {batch_id}', 'ip': ip})
            return {'jobId': job_id, 'status': 'QUEUED'}

        return self.repos.transaction(tx_fn)
