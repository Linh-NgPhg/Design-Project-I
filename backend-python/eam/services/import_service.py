import os
import re
import secrets
import time
from datetime import date

from .. import metrics
from ..errors import AppError
from ..util.dates import utcnow
from ..util.excel import read_list
from .row_validators import MAX_LEN, validator_for

BATCH_TYPES = ['CREATE', 'PRESERVE', 'REVOKE']
EXCEL_EXTENSIONS = ['.xlsx']
JOB_OF = {'CREATE': 'CREATE_ACCOUNTS', 'PRESERVE': 'PRESERVE_ACCOUNTS'}


def _ext(name):
    return os.path.splitext(name or '')[1].lower()


def _is_pdf(f):
    return bool(f) and _ext(f.original_name) == '.pdf' and (f.content or b'')[:4] == b'%PDF'


def _valid_decision(f, no, day):
    """Quyết định phải là .pdf, kèm số (tối đa 50 ký tự) và ngày ký có thật."""
    if not _is_pdf(f) or not no or len(no) > 50 or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', day or ''):
        return False
    try:
        return bool(date.fromisoformat(day))
    except ValueError:
        return False


def _check_decision(type_, f, no, day, max_bytes):
    """Bảo lưu bắt buộc có Quyết định; đã đính kèm (Bảo lưu hoặc Thu hồi) thì phải hợp lệ và không vượt dung lượng."""
    if type_ == 'PRESERVE' and not f:
        raise AppError('E-DECISION')
    if f and not _valid_decision(f, no, day):
        raise AppError('E-DECISION', 'Quyết định đính kèm chưa hợp lệ: cần tệp .pdf, kèm số và ngày ký Quyết định. Hãy bổ sung rồi bấm "Kiểm tra tệp".')
    if f and f.size > max_bytes:
        raise AppError('E-FILE-SIZE', 'Tệp Quyết định vượt quá dung lượng cho phép. Hãy giảm dung lượng tệp .pdf rồi tải lại.')


def _stored_row(r, type_):
    """Dòng lưu cho bản xem trước: cắt theo độ dài cột (dòng quá dài đã bị đánh dấu lỗi). Email trong tệp M.01 bị bỏ qua vì website tự sinh."""
    out = {k: r[k][:MAX_LEN[k]] for k in ('studentId', 'cccd', 'fullName', 'academicYear', 'phone')}
    return {'rowNo': r['rowNo'], **out, 'emailAddress': '' if type_ == 'CREATE' else r['email'].lower()[:MAX_LEN['email']]}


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
        Tiền điều kiện: file là .xlsx và không vượt giới hạn; type_ thuộc {CREATE, PRESERVE, REVOKE};
        nếu type_ = PRESERVE thì decision là .pdf kèm số và ngày Quyết định.
        Hậu điều kiện: tạo ImportBatch VALIDATED, mỗi dòng có danh sách lỗi; không đổi Student và EmailAccount.
        """
        if not file:
            raise AppError('E-FILE-FORMAT')
        if _ext(file.original_name) == '.xls':
            raise AppError('E-FILE-FORMAT', f'Tệp "{file.original_name}" là định dạng Excel cũ (.xls). Hãy mở tệp bằng Excel, chọn File > Save As > Excel Workbook (.xlsx) rồi tải lại.')
        if _ext(file.original_name) not in EXCEL_EXTENSIONS:
            raise AppError('E-FILE-FORMAT', f'Tệp "{file.original_name}" không phải Excel. Hãy chọn tệp .xlsx theo mẫu M.01/M.02.')
        if file.size > self.config.max_upload_bytes:
            raise AppError('E-FILE-SIZE')
        if type_ not in BATCH_TYPES:
            raise AppError('E-TEMPLATE', 'Loại quy trình không hợp lệ (CREATE, PRESERVE hoặc REVOKE).')
        _check_decision(type_, decision, decision_no, decision_date, self.config.max_upload_bytes)

        started = time.perf_counter()
        rows = read_list(file.content, type_)
        if not rows:
            raise AppError('E-ROW', 'Tệp không có dòng dữ liệu nào dưới dòng tiêu đề. Điền danh sách vào tệp rồi tải lại.')
        errors = validator_for(type_)(rows, self.repos)
        metrics.import_validate.observe(time.perf_counter() - started)
        source_path = self._store('imports', file, _ext(file.original_name))
        decision_path = self._store('decisions', decision, '.pdf') if decision else None

        def tx_fn(tx):
            decision_id = tx.insert_decision({'decisionNo': decision_no, 'issuedDate': decision_date, 'pdfPath': decision_path}) if decision else None
            batch_id = tx.insert_batch({'processType': type_, 'status': 'VALIDATED', 'sourceFilePath': source_path, 'decisionId': decision_id,
                                        'uploadedBy': staff['staffId'], 'uploadedAt': self.clock()})
            tx.insert_rows(batch_id, [_stored_row(r, type_) for r in rows])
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
