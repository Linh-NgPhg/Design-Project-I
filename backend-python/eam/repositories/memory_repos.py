"""
Bản cài đặt Repository trong bộ nhớ (fake) dùng cho kiểm thử đơn vị/tích hợp không cần MySQL.
Cùng hợp đồng phương thức với MySqlRepos; giữ cả các ràng buộc quan trọng (UNIQUE, hồ sơ chỉ đọc).
Dữ liệu là dict khóa camelCase (trùng hợp đồng JSON của API). Mọi phương thức được khóa (RLock) vì
API (nhiều luồng) và worker cùng truy cập.
"""
import copy
import functools
import threading

from .. import correlation
from ..util.dates import compute_deletion_date, compute_retention_until, utcnow, ymd


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return fn(self, *args, **kwargs)
    return wrapper


def _synchronized(cls):
    for name, fn in list(vars(cls).items()):
        if callable(fn) and not name.startswith('__'):
            setattr(cls, name, _locked(fn))
    return cls


def _find(items, pred):
    return next((x for x in items if pred(x)), None)


@_synchronized
class MemoryRepos:
    def __init__(self):
        self._lock = threading.RLock()
        self._leased = False
        self.s = {'seq': {}, 'staff': [], 'audit': [], 'students': [], 'accounts': [], 'decisions': [], 'batches': [], 'rows': [],
                  'errors': [], 'notifications': [], 'jobs': [], 'records': [], 'details': []}

    def _id(self, t):
        self.s['seq'][t] = self.s['seq'].get(t, 0) + 1
        return self.s['seq'][t]

    def transaction(self, fn):
        snap = copy.deepcopy(self.s)
        try:
            return fn(self)
        except BaseException:
            self.s = snap
            raise

    # ---- staff, audit
    def find_staff_by_email(self, email):
        return _find(self.s['staff'], lambda x: x['email'] == email)

    def find_staff_by_id(self, staff_id):
        return _find(self.s['staff'], lambda x: x['staffId'] == staff_id)

    def create_staff(self, st):
        if any(x['email'] == st['email'] for x in self.s['staff']):
            raise ValueError('UNIQUE email')
        r = {'staffId': self._id('staff'), 'email': st['email'], 'passwordHash': st['passwordHash'], 'fullName': st['fullName'], 'isActive': st.get('isActive', True),
             'isAdmin': st.get('isAdmin', False), 'mustChangePassword': st.get('mustChangePassword', False)}
        self.s['staff'].append(r)
        return r['staffId']

    def list_staff(self):
        return [dict(x) for x in self.s['staff']]

    def update_staff(self, staff_id, patch):
        self.find_staff_by_id(staff_id).update(patch)

    def lock_active_admin_ids(self):
        return [x['staffId'] for x in self.s['staff'] if x['isAdmin'] and x['isActive']]

    def add_audit(self, a):
        self.s['audit'].append({'logId': self._id('audit'), 'staffId': a.get('staffId'), 'action': a['action'], 'target': a.get('target'), 'ip': a.get('ip') or '', 'createdAt': utcnow()})

    # ---- students
    def find_student(self, student_id):
        return _find(self.s['students'], lambda x: x['studentId'] == student_id)

    def find_student_by_cccd(self, cccd):
        return _find(self.s['students'], lambda x: x['cccd'] == cccd)

    def insert_student(self, st):
        if any(x['studentId'] == st['studentId'] or x['cccd'] == st['cccd'] for x in self.s['students']):
            raise ValueError('UNIQUE student')
        self.s['students'].append({'phone': None, **st})

    # ---- accounts
    def _acc(self, a):
        if not a:
            return None
        st = self.find_student(a['studentId']) or {}
        return {**a, 'scheduledDeletionDate': compute_deletion_date(a['noticeSentAt']) if a.get('noticeSentAt') else None,
                'fullName': st.get('fullName'), 'cccd': st.get('cccd'), 'academicYear': st.get('academicYear'), 'phone': st.get('phone')}

    def find_account_by_address(self, addr):
        return self._acc(_find(self.s['accounts'], lambda x: x['emailAddress'] == addr))

    def get_account(self, email_id):
        return self._acc(_find(self.s['accounts'], lambda x: x['emailId'] == email_id))

    def find_live_account_by_student(self, student_id):
        return self._acc(_find(self.s['accounts'], lambda x: x['studentId'] == student_id and x['status'] != 'DELETED'))

    def insert_account(self, a):
        if any(x['emailAddress'] == a['emailAddress'] for x in self.s['accounts']):
            raise ValueError('UNIQUE email_address')
        r = {'emailId': self._id('acc'), 'studentId': a['studentId'], 'emailAddress': a['emailAddress'], 'status': a['status'],
             'activatedAt': a['activatedAt'], 'noticeSentAt': None, 'deletedAt': None}
        self.s['accounts'].append(r)
        return r['emailId']

    def list_created_accounts(self, batch_id):
        records = {r['recordId'] for r in self.s['records'] if r['batchId'] == batch_id}
        created = [self.get_account(d['emailId']) for d in self.s['details']
                   if d['recordId'] in records and d['action'] == 'CREATED' and d['result'] == 'SUCCESS']
        return [{k: a[k] for k in ('emailAddress', 'fullName', 'studentId', 'academicYear')} for a in created]

    def update_account(self, email_id, patch):
        _find(self.s['accounts'], lambda x: x['emailId'] == email_id).update(patch)

    def search_accounts(self, filter=None):
        f = filter or {}
        needle = (f.get('q') or '').lower()
        status = f.get('status')
        limit = f.get('limit', 200)
        out = []
        for a in (self._acc(x) for x in self.s['accounts']):
            if status and a['status'] != status:
                continue
            if needle and not (needle in a['studentId'].lower() or needle in a['emailAddress'].lower() or needle in (a['fullName'] or '').lower()):
                continue
            out.append(a)
        return out[:limit]

    def list_due(self, today):
        return [self._acc(a) for a in self.s['accounts']
                if a['status'] == 'PENDING_DELETION' and a['noticeSentAt'] and compute_deletion_date(a['noticeSentAt']) <= today]

    # ---- decisions
    def insert_decision(self, d):
        r = {'decisionId': self._id('dec'), **d}
        self.s['decisions'].append(r)
        return r['decisionId']

    def get_decision(self, decision_id):
        return _find(self.s['decisions'], lambda x: x['decisionId'] == decision_id)

    # ---- batches
    def insert_batch(self, b):
        r = {'batchId': self._id('batch'), 'decisionId': None, 'confirmedBy': None, 'confirmedAt': None, **b}
        self.s['batches'].append(r)
        return r['batchId']

    def get_batch(self, batch_id):
        b = _find(self.s['batches'], lambda x: x['batchId'] == batch_id)
        return dict(b) if b else None

    def update_batch(self, batch_id, patch):
        _find(self.s['batches'], lambda x: x['batchId'] == batch_id).update(patch)

    def list_batches(self, filter=None):
        f = filter or {}
        out = [b for b in self.s['batches']
               if (not f.get('type') or b['processType'] == f['type']) and (not f.get('status') or b['status'] == f['status'])
               and (not f.get('from') or ymd(b['uploadedAt']) >= f['from']) and (not f.get('to') or ymd(b['uploadedAt']) <= f['to'])]
        out.sort(key=lambda b: -b['batchId'])
        return [{**b, 'total': sum(1 for r in self.s['rows'] if r['batchId'] == b['batchId'])} for b in out]

    def insert_rows(self, batch_id, rows):
        for r in rows:
            self.s['rows'].append({'batchId': batch_id, 'studentId': '', 'cccd': '', 'fullName': '', 'academicYear': '', 'phone': '',
                                   'emailAddress': '', 'result': 'PENDING', 'failReason': None, **r})

    def insert_errors(self, batch_id, errs):
        for e in errs:
            self.s['errors'].append({'errorId': self._id('err'), 'batchId': batch_id, 'columnName': None, **e})

    def count_rows(self, batch_id):
        return sum(1 for r in self.s['rows'] if r['batchId'] == batch_id)

    def count_error_rows(self, batch_id):
        return len({e['rowNo'] for e in self.s['errors'] if e['batchId'] == batch_id})

    def _with_err(self, r):
        errs = [{'column': e['columnName'], 'code': e['errorCode'], 'message': e['message']}
                for e in self.s['errors'] if e['batchId'] == r['batchId'] and e['rowNo'] == r['rowNo']]
        return {**r, 'errors': errs}

    def _rows_of(self, batch_id):
        return sorted((r for r in self.s['rows'] if r['batchId'] == batch_id), key=lambda r: r['rowNo'])

    def list_rows(self, batch_id, offset=0, limit=50, only_errors=False):
        rows = [self._with_err(r) for r in self._rows_of(batch_id)]
        if only_errors:
            rows = [r for r in rows if r['errors']]
        return rows[offset:offset + limit]

    def all_rows(self, batch_id):
        return [dict(r) for r in self._rows_of(batch_id)]

    def set_row_result(self, batch_id, row_no, result, fail_reason=None):
        _find(self.s['rows'], lambda r: r['batchId'] == batch_id and r['rowNo'] == row_no).update({'result': result, 'failReason': fail_reason})

    # ---- notifications
    def get_notification(self, batch_id, email_id):
        return _find(self.s['notifications'], lambda n: n['batchId'] == batch_id and n['emailId'] == email_id)

    def save_notification(self, n):
        cur = self.get_notification(n['batchId'], n['emailId'])
        if cur:
            cur.update({'status': n['status'], 'sentAt': n.get('sentAt') or cur['sentAt'], 'lastError': n.get('lastError'), 'attempts': cur['attempts'] + 1})
            return
        self.s['notifications'].append({'notificationId': self._id('notif'), 'batchId': n['batchId'], 'emailId': n['emailId'], 'status': n['status'],
                                        'attempts': 1, 'sentAt': n.get('sentAt'), 'lastError': n.get('lastError')})

    def list_notifications(self, batch_id, status=None):
        return [dict(n) for n in self.s['notifications'] if n['batchId'] == batch_id and (not status or n['status'] == status)]

    def count_pending_deletion_for_batch(self, batch_id):
        status_of = {a['emailId']: a['status'] for a in self.s['accounts']}
        return sum(1 for n in self.s['notifications']
                   if n['batchId'] == batch_id and n['status'] == 'SENT' and status_of.get(n['emailId']) == 'PENDING_DELETION')

    def find_notice_batch_of_account(self, email_id):
        n = _find(self.s['notifications'], lambda x: x['emailId'] == email_id and x['status'] == 'SENT')
        return n['batchId'] if n else None

    # ---- jobs
    def insert_job(self, j):
        r = {'jobId': self._id('job'), 'batchId': j.get('batchId'), 'jobType': j['jobType'], 'status': j.get('status', 'QUEUED'), 'total': j.get('total', 0),
             'succeeded': 0, 'failed': 0, 'createdAt': utcnow(), 'startedAt': None, 'finishedAt': None,
             'correlationId': correlation.get()}
        self.s['jobs'].append(r)
        return r['jobId']

    def get_job(self, job_id):
        j = _find(self.s['jobs'], lambda x: x['jobId'] == job_id)
        return dict(j) if j else None

    def update_job(self, job_id, patch):
        j = _find(self.s['jobs'], lambda x: x['jobId'] == job_id)
        nxt = {**j, **patch}
        if nxt['succeeded'] + nxt['failed'] > nxt['total']:
            raise ValueError('CHECK job counts')
        j.update(patch)

    def requeue_running_jobs(self):
        """Đưa các job RUNNING bị bỏ dở về hàng đợi; mọi bộ xử lý job đều lũy đẳng nên chạy lại an toàn."""
        for j in self.s['jobs']:
            if j['status'] == 'RUNNING':
                j['status'] = 'QUEUED'

    def acquire_worker_lease(self):
        """Dữ liệu chỉ nằm trong một tiến trình nên luôn được nhận khóa."""
        if not self._leased:
            self._leased = True
            self.requeue_running_jobs()
        return True

    def claim_next_job(self):
        queued = sorted((x for x in self.s['jobs'] if x['status'] == 'QUEUED'), key=lambda x: x['jobId'])
        if not queued:
            return None
        j = queued[0]
        j['status'] = 'RUNNING'
        j['startedAt'] = utcnow()
        return dict(j)

    # ---- thống kê cho màn hình Tổng quan và metrics
    def count_accounts_by_status(self):
        out = {}
        for a in self.s['accounts']:
            out[a['status']] = out.get(a['status'], 0) + 1
        return out

    def list_active_jobs(self):
        return [dict(j) for j in sorted(self.s['jobs'], key=lambda x: -x['jobId']) if j['status'] in ('QUEUED', 'RUNNING')][:20]

    def job_counts(self):
        out = {}
        for j in self.s['jobs']:
            out[(j['jobType'], j['status'])] = out.get((j['jobType'], j['status']), 0) + 1
        return [{'jobType': t, 'status': st, 'n': n} for (t, st), n in out.items()]

    def notice_counts(self):
        out = {}
        for n in self.s['notifications']:
            out[n['status']] = out.get(n['status'], 0) + 1
        return out

    def find_active_job(self, batch_id, job_type):
        return _find(self.s['jobs'], lambda j: j['batchId'] == batch_id and j['jobType'] == job_type and j['status'] in ('QUEUED', 'RUNNING'))

    # ---- work records (chỉ thêm, không sửa, không xóa: DR-03)
    def _rec(self, r):
        b = _find(self.s['batches'], lambda x: x['batchId'] == r['batchId'])
        handler, uploader = (self.find_staff_by_id(i) if i else None for i in (b['confirmedBy'], b['uploadedBy']))
        return {**r, 'uploadedByName': uploader and uploader['fullName'], 'confirmedByName': handler and handler['fullName'],
                'confirmedAt': b['confirmedAt'], 'retentionUntil': compute_retention_until(r['archivedAt']), 'processType': b['processType'], 'decisionId': b['decisionId'], 'uploadedBy': b['uploadedBy']}

    def find_record_by_batch(self, batch_id):
        r = _find(self.s['records'], lambda x: x['batchId'] == batch_id)
        return self._rec(r) if r else None

    def insert_record(self, rec):
        if any(x['batchId'] == rec['batchId'] for x in self.s['records']):
            raise ValueError('UNIQUE work_record.batch_id')
        r = {'recordId': self._id('rec'), 'batchId': rec['batchId'], 'archivedAt': rec['archivedAt']}
        self.s['records'].append(r)
        return r['recordId']

    def insert_details(self, record_id, details):
        for d in details:
            self.s['details'].append({'detailId': self._id('det'), 'recordId': record_id, 'emailId': None, 'note': None, **d})

    def list_records(self, filter=None):
        f = filter or {}
        recs = [self._rec(r) for r in self.s['records']]
        recs = [r for r in recs if (not f.get('type') or r['processType'] == f['type'])
                and (not f.get('from') or ymd(r['archivedAt']) >= f['from']) and (not f.get('to') or ymd(r['archivedAt']) <= f['to'])]
        recs.sort(key=lambda r: -r['recordId'])
        return [{**r, 'detailCount': sum(1 for d in self.s['details'] if d['recordId'] == r['recordId'])} for r in recs]

    def get_record(self, record_id):
        r = _find(self.s['records'], lambda x: x['recordId'] == record_id)
        return self._rec(r) if r else None

    def _det(self, d):
        st = self.find_student(d['studentId']) or {}
        a = _find(self.s['accounts'], lambda x: x['emailId'] == d['emailId'])
        return {**d, 'fullName': st.get('fullName'), 'cccd': st.get('cccd'), 'academicYear': st.get('academicYear'), 'phone': st.get('phone'),
                'emailAddress': a['emailAddress'] if a else None}

    def list_details(self, record_id):
        return [self._det(d) for d in self.s['details'] if d['recordId'] == record_id]

    def list_details_by_email(self, email_id):
        return [self._det(d) for d in self.s['details'] if d['emailId'] == email_id]

    # Mô phỏng quyền/trigger của MySQL: mọi cập nhật hoặc xóa hồ sơ đều bị từ chối.
    def update_record(self, *args):
        raise PermissionError('work_record la chi doc')

    def delete_record(self, *args):
        raise PermissionError('work_record la chi doc')
