import re

from ..errors import AppError
from ..util.dates import utcnow, ymd
from ..util.excel import write_record


class WorkRecordService:
    def __init__(self, repos, clock=utcnow):
        self.repos = repos
        self.clock = clock

    def ensure_record(self, batch_id, repos=None):
        """Bảo đảm đợt có hồ sơ (mỗi đợt đúng một hồ sơ, DR-03/SR-F03) và trả recordId."""
        repos = repos or self.repos
        cur = repos.find_record_by_batch(batch_id)
        if cur:
            return cur['recordId']
        return repos.insert_record({'batchId': batch_id, 'archivedAt': self.clock()})

    def list(self, filter):
        return self.repos.list_records(filter)

    def get(self, record_id):
        rec = self.repos.get_record(record_id)
        if not rec:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy hồ sơ công việc.')
        details = self.repos.list_details(record_id)
        decision = self.repos.get_decision(rec['decisionId']) if rec['decisionId'] else None
        return {**rec, 'decision': {'decisionNo': decision['decisionNo'], 'issuedDate': decision['issuedDate']} if decision else None, 'details': details}

    def export(self, record_id):
        """Xuất Excel theo cột mẫu; hồ sơ không bị thay đổi; hồ sơ hết hạn lưu thì từ chối."""
        rec = self.get(record_id)
        if rec['retentionUntil'] < ymd(self.clock()):
            raise AppError('E-EXPIRED')
        return write_record(rec['processType'], rec['details'], rec['confirmedByName'] or rec['uploadedByName'])

    def decision_file(self, record_id):
        rec = self.repos.get_record(record_id)
        if not rec:
            raise AppError('E-NOT-FOUND', 'Không tìm thấy hồ sơ công việc.')
        d = self.repos.get_decision(rec['decisionId']) if rec['decisionId'] else None
        if not d:
            raise AppError('E-NOT-FOUND', 'Hồ sơ này không có Quyết định đính kèm.')
        try:
            with open(d['pdfPath'], 'rb') as fh:
                content = fh.read()
        except OSError:
            raise AppError('E-NOT-FOUND', 'Không đọc được tệp Quyết định trong kho tệp.') from None
        safe_no = re.sub(r'[^\w-]', '_', d['decisionNo'], flags=re.ASCII)
        return {'buffer': content, 'name': f'Quyet-dinh-{safe_no}.pdf'}
