from ..errors import AppError


class RevocationService:
    def __init__(self, repos):
        self.repos = repos

    def list(self, filter):
        return self.repos.list_batches({**filter, 'type': 'REVOKE'})

    def _batch(self, batch_id):
        b = self.repos.get_batch(batch_id)
        if not b or b['processType'] != 'REVOKE':
            raise AppError('E-NOT-FOUND', 'Không tìm thấy đợt thu hồi.')
        return b

    def detail(self, batch_id):
        """Sinh viên trong đợt, trạng thái thư và ngày dự kiến xóa."""
        batch = self._batch(batch_id)
        rows = self.repos.all_rows(batch_id)
        notes = {n['emailId']: n for n in self.repos.list_notifications(batch_id)}
        items = []
        for r in rows:
            acc = self.repos.find_account_by_address(r['emailAddress'])
            n = notes.get(acc['emailId']) if acc else None
            items.append({'row': r['rowNo'], 'email': r['emailAddress'], 'studentId': acc and acc['studentId'], 'fullName': acc and acc['fullName'],
                          'accountStatus': acc and acc['status'], 'noticeStatus': n['status'] if n else 'NOT_SENT', 'attempts': n['attempts'] if n else 0,
        return {'batchId': batch_id, 'status': batch['status'], 'uploadedAt': batch['uploadedAt'], 'items': items}

    def request_notices(self, batch_id, staff, ip=None):
        """Tiền điều kiện: status = NOTICE_PENDING và chưa có job đang chạy. Trả jobId ngay, không chờ gửi xong."""
        batch = self._batch(batch_id)
        if batch['status'] != 'NOTICE_PENDING' or self.repos.find_active_job(batch_id, 'SEND_NOTICES'):
            raise AppError('E-ALREADY-SENT')
        total = self.repos.count_rows(batch_id)
        job_id = self.repos.insert_job({'batchId': batch_id, 'jobType': 'SEND_NOTICES', 'total': total})
        self.repos.add_audit({'staffId': staff['staffId'], 'action': 'SEND_NOTICES', 'target': f'batch {batch_id}', 'ip': ip})
        return {'jobId': job_id, 'status': 'QUEUED', 'total': total}

    def retry_failed(self, batch_id, staff, ip=None):
        self._batch(batch_id)
        if not failed:
            raise AppError('E-NOT-FOUND', 'Đợt này không có thư lỗi cần gửi lại.')
        if self.repos.find_active_job(batch_id, 'SEND_NOTICES'):
            raise AppError('E-ALREADY-SENT')
        job_id = self.repos.insert_job({'batchId': batch_id, 'jobType': 'SEND_NOTICES', 'total': len(failed)})
        self.repos.add_audit({'staffId': staff['staffId'], 'action': 'RETRY_NOTICES', 'target': f'batch {batch_id}', 'ip': ip})
        return {'jobId': job_id, 'status': 'QUEUED', 'total': len(failed)}
