"""
Bản cài đặt Repository trên MySQL 8 (InnoDB). Mọi câu lệnh dùng tham số (%s) để chống SQL injection.
MySqlRepos(pool) chạy mỗi lệnh trên một kết nối của pool; MySqlRepos(pool, conn) dùng một kết nối đang trong giao dịch.
Kết quả là dict khóa camelCase; thời điểm là datetime UTC, cột DATE là chuỗi YYYY-MM-DD.
"""
import threading
from datetime import date, datetime, timezone

import pymysql

from .. import correlation
from ..util.dates import UTC


def _param(v):
    if isinstance(v, datetime) and v.tzinfo is not None:
        return v.astimezone(timezone.utc).replace(tzinfo=None)  # CSDL lưu giờ UTC
    return v


def _fix(row):
    out = {}
    for k, v in row.items():
        if isinstance(v, datetime):
            v = v.replace(tzinfo=UTC)
        elif isinstance(v, date):
            v = v.isoformat()
        out[k] = v
    return out


def _placeholders(n):
    return ','.join(['%s'] * n)


ACC = """SELECT a.email_id emailId, a.student_id studentId, a.email_address emailAddress, a.status, a.activated_at activatedAt, a.notice_sent_at noticeSentAt,
  a.scheduled_deletion_date scheduledDeletionDate, a.deleted_at deletedAt, s.full_name fullName, s.cccd, s.academic_year academicYear, s.phone
  FROM email_account a JOIN student s ON s.student_id = a.student_id"""
STAFF = 'SELECT staff_id staffId, email, password_hash passwordHash, full_name fullName, is_active isActive, is_admin isAdmin, must_change_password mustChangePassword FROM admin_staff'
STUDENT = 'SELECT student_id studentId, cccd, full_name fullName, academic_year academicYear, phone FROM student'
BATCH = ('SELECT batch_id batchId, process_type processType, status, source_file_path sourceFilePath, decision_id decisionId, uploaded_by uploadedBy, '
         'uploaded_at uploadedAt, confirmed_by confirmedBy, confirmed_at confirmedAt FROM import_batch')
ROW = ("SELECT batch_id batchId, row_no rowNo, COALESCE(student_id,'') studentId, COALESCE(cccd,'') cccd, COALESCE(full_name,'') fullName, "
       "COALESCE(academic_year,'') academicYear, COALESCE(phone,'') phone, COALESCE(email_address,'') emailAddress, result, fail_reason failReason FROM import_row")
NOTIF = 'SELECT notification_id notificationId, batch_id batchId, email_id emailId, status, attempts, sent_at sentAt, last_error lastError FROM notification'
JOB = ('SELECT job_id jobId, batch_id batchId, job_type jobType, status, total, succeeded, failed, created_at createdAt, started_at startedAt, '
       'finished_at finishedAt, correlation_id correlationId FROM job')
REC_COLS = ('r.record_id recordId, r.batch_id batchId, r.archived_at archivedAt, r.retention_until retentionUntil, b.process_type processType, '
            'b.decision_id decisionId, b.uploaded_by uploadedBy, b.confirmed_at confirmedAt, up.full_name uploadedByName, cf.full_name confirmedByName')
REC_FROM = ('FROM work_record r JOIN import_batch b ON b.batch_id = r.batch_id JOIN admin_staff up ON up.staff_id = b.uploaded_by '
            'LEFT JOIN admin_staff cf ON cf.staff_id = b.confirmed_by')
REC = f'SELECT {REC_COLS} {REC_FROM}'
DET = """SELECT d.detail_id detailId, d.record_id recordId, d.student_id studentId, d.email_id emailId, d.action, d.result, d.note, d.action_at actionAt,
  s.full_name fullName, s.cccd, s.academic_year academicYear, s.phone, a.email_address emailAddress
  FROM work_record_detail d LEFT JOIN student s ON s.student_id = d.student_id LEFT JOIN email_account a ON a.email_id = d.email_id"""


class MySqlRepos:
    def __init__(self, pool, conn=None):
        self.pool = pool
        self.conn = conn
        self._lease_conn = None
        self._lease_lock = threading.Lock()

    def transaction(self, fn):
        if self.conn is not None:
            return fn(self)  # đã ở trong giao dịch
        with self.pool.connection() as conn:
            conn.begin()
            try:
                out = fn(MySqlRepos(self.pool, conn))
                conn.commit()
                return out
            except BaseException:
                conn.rollback()
                raise

    def _execute(self, sql, params=(), many=False):
        def run(conn):
            with conn.cursor() as cur:
                if many:
                    cur.executemany(sql, [tuple(_param(v) for v in p) for p in params])
                else:
                    cur.execute(sql, tuple(_param(v) for v in params))
                rows = cur.fetchall() if cur.description else []
                return rows, cur.lastrowid, cur.rowcount
        if self.conn is not None:
            return run(self.conn)
        with self.pool.connection() as conn:
            return run(conn)

    def q(self, sql, params=()):
        return [_fix(r) for r in self._execute(sql, params)[0]]

    def one(self, sql, params=()):
        r = self.q(sql, params)
        return r[0] if r else None

    def insert(self, sql, params=()):
        return self._execute(sql, params)[1]

    def _update(self, table, key_col, key, patch, mapping):
        cols = [k for k in patch if k in mapping]
        if not cols:
            return
        sets = ', '.join(f'{mapping[k]} = %s' for k in cols)
        self._execute(f'UPDATE {table} SET {sets} WHERE {key_col} = %s', [patch[k] for k in cols] + [key])

    # ---- staff, audit
    def _staff(self, r):
        return {**r, **{k: bool(r[k]) for k in ('isActive', 'isAdmin', 'mustChangePassword')}} if r else None

    def find_staff_by_email(self, email):
        return self._staff(self.one(f'{STAFF} WHERE email = %s', [email]))

    def find_staff_by_id(self, staff_id):
        return self._staff(self.one(f'{STAFF} WHERE staff_id = %s', [staff_id]))

    def create_staff(self, st):
        return self.insert('INSERT INTO admin_staff (email, password_hash, full_name, is_active, is_admin, must_change_password) VALUES (%s,%s,%s,%s,%s,%s)',
                           [st['email'], st['passwordHash'], st['fullName'], st.get('isActive', True), st.get('isAdmin', False), st.get('mustChangePassword', False)])

    def list_staff(self):
        return [self._staff(r) for r in self.q(f'{STAFF} ORDER BY staff_id')]

    def update_staff(self, staff_id, patch):
        self._update('admin_staff', 'staff_id', staff_id, patch, {'passwordHash': 'password_hash', 'isActive': 'is_active', 'isAdmin': 'is_admin',
                                                                  'mustChangePassword': 'must_change_password'})

    def lock_active_admin_ids(self):
        """Khóa các dòng quản trị viên tới hết giao dịch."""
        return [r['id'] for r in self.q('SELECT staff_id id FROM admin_staff WHERE is_admin AND is_active ORDER BY staff_id FOR UPDATE')]

    def add_audit(self, a):
        self._execute('INSERT INTO audit_log (staff_id, action, target, ip_address, created_at) VALUES (%s,%s,%s,%s,UTC_TIMESTAMP())',
                      [a.get('staffId'), a['action'], a.get('target'), a.get('ip') or '-'])

    # ---- students
    def find_student(self, student_id):
        return self.one(f'{STUDENT} WHERE student_id = %s', [student_id])

    def find_student_by_cccd(self, cccd):
        return self.one(f'{STUDENT} WHERE cccd = %s', [cccd])

    def insert_student(self, s):
        self._execute('INSERT INTO student (student_id, cccd, full_name, academic_year, phone) VALUES (%s,%s,%s,%s,%s)',
                      [s['studentId'], s['cccd'], s['fullName'], s['academicYear'], s.get('phone') or None])

    # ---- accounts
    def find_account_by_address(self, addr):
        return self.one(f'{ACC} WHERE a.email_address = %s', [addr])

    def get_account(self, email_id):
        return self.one(f'{ACC} WHERE a.email_id = %s', [email_id])

    def find_live_account_by_student(self, student_id):
        return self.one(f"{ACC} WHERE a.student_id = %s AND a.status <> 'DELETED' LIMIT 1", [student_id])

    def insert_account(self, a):
        return self.insert('INSERT INTO email_account (student_id, email_address, status, activated_at) VALUES (%s,%s,%s,%s)',
                           [a['studentId'], a['emailAddress'], a['status'], a['activatedAt']])

    def list_created_accounts(self, batch_id):
        return self.q('SELECT a.email_address emailAddress, s.full_name fullName, a.student_id studentId, s.academic_year academicYear '
                      'FROM work_record r JOIN work_record_detail d ON d.record_id = r.record_id JOIN email_account a ON a.email_id = d.email_id '
                      "JOIN student s ON s.student_id = a.student_id WHERE r.batch_id = %s AND d.action = 'CREATED' AND d.result = 'SUCCESS' "
                      'ORDER BY d.detail_id', [batch_id])

    def update_account(self, email_id, patch):
        self._update('email_account', 'email_id', email_id, patch, {'status': 'status', 'noticeSentAt': 'notice_sent_at', 'deletedAt': 'deleted_at'})

    def search_accounts(self, filter=None):
        f = filter or {}
        where, p = [], []
        if f.get('status'):
            where.append('a.status = %s')
            p.append(f['status'])
        if f.get('q'):
            where.append('(a.student_id LIKE %s OR a.email_address LIKE %s OR s.full_name LIKE %s)')
            p += [f"%{f['q']}%"] * 3
        clause = ('WHERE ' + ' AND '.join(where)) if where else ''
        return self.q(f'{ACC} {clause} ORDER BY a.email_id DESC LIMIT %s', p + [f.get('limit', 200)])

    def list_due(self, today):
        return self.q(f"{ACC} WHERE a.status = 'PENDING_DELETION' AND a.scheduled_deletion_date <= %s", [today])

    # ---- decisions
    def insert_decision(self, d):
        return self.insert('INSERT INTO decision (decision_no, issued_date, pdf_path) VALUES (%s,%s,%s)', [d['decisionNo'], d['issuedDate'], d['pdfPath']])

    def get_decision(self, decision_id):
        return self.one('SELECT decision_id decisionId, decision_no decisionNo, issued_date issuedDate, pdf_path pdfPath FROM decision WHERE decision_id = %s', [decision_id])

    # ---- batches
    def insert_batch(self, b):
        return self.insert('INSERT INTO import_batch (process_type, status, source_file_path, decision_id, uploaded_by, uploaded_at) VALUES (%s,%s,%s,%s,%s,%s)',
                           [b['processType'], b['status'], b['sourceFilePath'], b.get('decisionId'), b['uploadedBy'], b['uploadedAt']])

    def get_batch(self, batch_id):
        return self.one(f'{BATCH} WHERE batch_id = %s', [batch_id])

    def update_batch(self, batch_id, patch):
        self._update('import_batch', 'batch_id', batch_id, patch, {'status': 'status', 'confirmedBy': 'confirmed_by', 'confirmedAt': 'confirmed_at'})

    def list_batches(self, filter=None):
        f = filter or {}
        where, p = [], []
        for key, cond in (('type', 'b.process_type = %s'), ('status', 'b.status = %s'), ('from', 'DATE(b.uploaded_at + INTERVAL 7 HOUR) >= %s'), ('to', 'DATE(b.uploaded_at + INTERVAL 7 HOUR) <= %s')):
            if f.get(key):
                where.append(cond)
                p.append(f[key])
        clause = ('WHERE ' + ' AND '.join(where)) if where else ''
        return self.q(f"""SELECT b.batch_id batchId, b.process_type processType, b.status, b.uploaded_at uploadedAt, b.decision_id decisionId,
            (SELECT COUNT(*) FROM import_row r WHERE r.batch_id = b.batch_id) total FROM import_batch b {clause} ORDER BY b.batch_id DESC""", p)

    def insert_rows(self, batch_id, rows):
        if not rows:
            return
        self._execute('INSERT INTO import_row (batch_id, row_no, student_id, cccd, full_name, academic_year, phone, email_address) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                      [[batch_id, r['rowNo'], r.get('studentId') or None, r.get('cccd') or None, r.get('fullName') or None, r.get('academicYear') or None,
                        r.get('phone') or None, r.get('emailAddress') or None] for r in rows], many=True)

    def insert_errors(self, batch_id, errs):
        if not errs:
            return
        self._execute('INSERT INTO import_error (batch_id, row_no, column_name, error_code, message) VALUES (%s,%s,%s,%s,%s)',
                      [[batch_id, e['rowNo'], e.get('columnName') or None, e['errorCode'], e['message']] for e in errs], many=True)

    def count_rows(self, batch_id):
        return self.one('SELECT COUNT(*) n FROM import_row WHERE batch_id = %s', [batch_id])['n']

    def count_error_rows(self, batch_id):
        return self.one('SELECT COUNT(DISTINCT row_no) n FROM import_error WHERE batch_id = %s', [batch_id])['n']

    def _attach_errors(self, batch_id, rows):
        if not rows:
            return rows
        nos = [r['rowNo'] for r in rows]
        errs = self.q(f'SELECT row_no rowNo, column_name col, error_code code, message FROM import_error WHERE batch_id = %s AND row_no IN ({_placeholders(len(nos))})',
                      [batch_id] + nos)
        return [{**r, 'errors': [{'column': e['col'], 'code': e['code'], 'message': e['message']} for e in errs if e['rowNo'] == r['rowNo']]} for r in rows]

    def list_rows(self, batch_id, offset=0, limit=50, only_errors=False):
        if only_errors:
            rows = self.q(f'{ROW} WHERE batch_id = %s AND row_no IN (SELECT row_no FROM import_error WHERE batch_id = %s) ORDER BY row_no LIMIT %s OFFSET %s',
                          [batch_id, batch_id, limit, offset])
        else:
            rows = self.q(f'{ROW} WHERE batch_id = %s ORDER BY row_no LIMIT %s OFFSET %s', [batch_id, limit, offset])
        return self._attach_errors(batch_id, rows)

    def all_rows(self, batch_id):
        return self.q(f'{ROW} WHERE batch_id = %s ORDER BY row_no', [batch_id])

    def set_row_result(self, batch_id, row_no, result, fail_reason=None):
        self._execute('UPDATE import_row SET result = %s, fail_reason = %s WHERE batch_id = %s AND row_no = %s', [result, fail_reason, batch_id, row_no])

    # ---- notifications
    def get_notification(self, batch_id, email_id):
        return self.one(f'{NOTIF} WHERE batch_id = %s AND email_id = %s', [batch_id, email_id])

    def save_notification(self, n):
        self._execute("""INSERT INTO notification (batch_id, email_id, status, attempts, sent_at, last_error) VALUES (%s,%s,%s,1,%s,%s)
            ON DUPLICATE KEY UPDATE status = VALUES(status), attempts = attempts + 1, sent_at = COALESCE(VALUES(sent_at), sent_at), last_error = VALUES(last_error)""",
                      [n['batchId'], n['emailId'], n['status'], n.get('sentAt'), n.get('lastError')])

    def list_notifications(self, batch_id, status=None):
        if status:
            return self.q(f'{NOTIF} WHERE batch_id = %s AND status = %s', [batch_id, status])
        return self.q(f'{NOTIF} WHERE batch_id = %s', [batch_id])

    def count_pending_deletion_for_batch(self, batch_id):
        return self.one("SELECT COUNT(*) n FROM notification n JOIN email_account a ON a.email_id = n.email_id "
                        "WHERE n.batch_id = %s AND n.status = 'SENT' AND a.status = 'PENDING_DELETION'", [batch_id])['n']

    def find_notice_batch_of_account(self, email_id):
        r = self.one("SELECT batch_id b FROM notification WHERE email_id = %s AND status = 'SENT' ORDER BY notification_id DESC LIMIT 1", [email_id])
        return r['b'] if r else None

    # ---- jobs
    def insert_job(self, j):
        return self.insert("INSERT INTO job (batch_id, job_type, status, total, created_at, correlation_id) VALUES (%s,%s,%s,%s,UTC_TIMESTAMP(),%s)",
                           [j.get('batchId'), j['jobType'], j.get('status', 'QUEUED'), j.get('total', 0), correlation.get()])

    def get_job(self, job_id):
        return self.one(f'{JOB} WHERE job_id = %s', [job_id])

    def update_job(self, job_id, patch):
        self._update('job', 'job_id', job_id, patch, {'status': 'status', 'total': 'total', 'succeeded': 'succeeded', 'failed': 'failed',
                                                      'startedAt': 'started_at', 'finishedAt': 'finished_at'})

    def requeue_running_jobs(self):
        """Đưa các job RUNNING bị bỏ dở về hàng đợi; mọi bộ xử lý job đều lũy đẳng nên chạy lại an toàn."""
        self._execute("UPDATE job SET status = 'QUEUED' WHERE status = 'RUNNING'")

    def acquire_worker_lease(self):
        """
        Mỗi thời điểm chỉ một worker hoạt động (ADR-02): khóa GET_LOCK giữ trên một kết nối riêng, MySQL tự nhả khi tiến trình
        dừng đột ngột. Worker vừa nhận khóa đưa các job dang dở về hàng đợi. Trả False nếu worker khác đang giữ khóa.
        """
        name = f'{self.pool.cfg.database}.worker'[:64]
        with self._lease_lock:
            if self._lease_conn is not None:
                try:
                    with self._lease_conn.cursor() as cur:
                        cur.execute('SELECT IS_USED_LOCK(%s) = CONNECTION_ID() ok', [name])
                        if cur.fetchone()['ok'] == 1:
                            return True
                except pymysql.MySQLError:
                    pass  # mất kết nối (ví dụ MySQL khởi động lại): xin lại khóa bên dưới
                self.release_worker_lease()
            conn = self.pool.new_connection()
            with conn.cursor() as cur:
                cur.execute('SELECT GET_LOCK(%s, 0) ok', [name])
                got = cur.fetchone()['ok'] == 1
            if not got:
                conn.close()
                return False
            self._lease_conn = conn
            self.requeue_running_jobs()
            return True

    def release_worker_lease(self):
        conn, self._lease_conn = self._lease_conn, None
        if conn is not None:
            try:
                conn.close()
            except pymysql.MySQLError:
                pass

    def claim_next_job(self):
        """Lấy job QUEUED cũ nhất và chuyển RUNNING một cách nguyên tử (hai worker không lấy trùng một job)."""
        for _ in range(5):
            nxt = self.one("SELECT job_id id FROM job WHERE status = 'QUEUED' ORDER BY created_at, job_id LIMIT 1")
            if not nxt:
                return None
            affected = self._execute("UPDATE job SET status = 'RUNNING', started_at = UTC_TIMESTAMP() WHERE job_id = %s AND status = 'QUEUED'", [nxt['id']])[2]
            if affected == 1:
                return self.get_job(nxt['id'])
        return None

    def find_active_job(self, batch_id, job_type):
        return self.one(f"{JOB} WHERE batch_id = %s AND job_type = %s AND status IN ('QUEUED','RUNNING') LIMIT 1", [batch_id, job_type])

    # ---- thống kê cho màn hình Tổng quan và metrics
    def count_accounts_by_status(self):
        return {r['status']: r['n'] for r in self.q('SELECT status, COUNT(*) n FROM email_account GROUP BY status')}

    def list_active_jobs(self):
        return self.q(f"{JOB} WHERE status IN ('QUEUED','RUNNING') ORDER BY job_id DESC LIMIT 20")

    def job_counts(self):
        return self.q('SELECT job_type jobType, status, COUNT(*) n FROM job GROUP BY job_type, status')

    def notice_counts(self):
        return {r['status']: r['n'] for r in self.q('SELECT status, COUNT(*) n FROM notification GROUP BY status')}

    # ---- work records
    def find_record_by_batch(self, batch_id):
        return self.one(f'{REC} WHERE r.batch_id = %s', [batch_id])

    def insert_record(self, rec):
        return self.insert('INSERT INTO work_record (batch_id, archived_at) VALUES (%s,%s)', [rec['batchId'], rec['archivedAt']])

    def insert_details(self, record_id, details):
        if not details:
            return
        self._execute('INSERT INTO work_record_detail (record_id, student_id, email_id, action, result, note, action_at) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                      [[record_id, d['studentId'], d.get('emailId') or None, d['action'], d['result'], d.get('note') or None, d['actionAt']] for d in details],
                      many=True)

    def list_records(self, filter=None):
        f = filter or {}
        where, p = [], []
        for key, cond in (('type', 'b.process_type = %s'), ('from', 'DATE(r.archived_at + INTERVAL 7 HOUR) >= %s'), ('to', 'DATE(r.archived_at + INTERVAL 7 HOUR) <= %s')):
            if f.get(key):
                where.append(cond)
                p.append(f[key])
        clause = ('WHERE ' + ' AND '.join(where)) if where else ''
        return self.q(f'SELECT {REC_COLS}, (SELECT COUNT(*) FROM work_record_detail d WHERE d.record_id = r.record_id) detailCount '
                      f'{REC_FROM} {clause} ORDER BY r.record_id DESC', p)

    def get_record(self, record_id):
        return self.one(f'{REC} WHERE r.record_id = %s', [record_id])

    def list_details(self, record_id):
        return self.q(f'{DET} WHERE d.record_id = %s ORDER BY d.detail_id', [record_id])

    def list_details_by_email(self, email_id):
        return self.q(f'{DET} WHERE d.email_id = %s ORDER BY d.detail_id', [email_id])
