"""Controller chỉ nhận yêu cầu, gọi Service và trả phản hồi; không chứa quy tắc nghiệp vụ."""
import re

from flask import Response, g, jsonify, request

from ..errors import AppError
from ..middleware.session_store import COOKIE_NAME, MAX_AGE_SECONDS
from ..middleware.upload import uploaded_file
from ..util.excel import write_credentials, write_template

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def to_id(v):
    if not re.fullmatch(r'[0-9]+', str(v)) or int(v) < 1:
        raise AppError('E-NOT-FOUND')
    return int(v)


def _filter_of(q):
    return {k: q.get(k) or None for k in ('status', 'from', 'to', 'type')}


def _int_or(v, default):
    try:
        return int(v) or default
    except (TypeError, ValueError):
        return default


def _download(content, mimetype, filename):
    return Response(content, mimetype=mimetype, headers={'Content-Disposition': f'attachment; filename="{filename}"'})


def _json_body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def controllers(s, sessions, secure_cookies=False):  # noqa: C901  (hàm dựng: mỗi controller là một hàm con ngắn, không lồng nhau)
    def login():
        body = _json_body()
        staff = s.auth.login(body.get('email'), body.get('password'), request.remote_addr)
        old = request.cookies.get(COOKIE_NAME)
        if old:
            sessions.destroy(old)  # tạo phiên mới khi đăng nhập (chống session fixation)
        return start_session(jsonify(staff), staff['staffId'])

    def start_session(res, staff_id):
        res.set_cookie(COOKIE_NAME, sessions.create(staff_id), max_age=MAX_AGE_SECONDS, httponly=True, samesite='Lax', secure=secure_cookies, path='/')
        return res

    def logout():
        sid = request.cookies.get(COOKIE_NAME)
        if sid:
            sessions.destroy(sid)
        res = Response(status=204)
        res.delete_cookie(COOKIE_NAME, path='/')
        return res

    def me():
        return jsonify(s.auth.public_staff(g.staff))

    def change_password():
        body, staff_id = _json_body(), g.staff['staffId']
        s.auth.change_password(g.staff, body.get('currentPassword'), body.get('newPassword'), request.remote_addr)
        sessions.destroy_staff(staff_id)  # đăng xuất mọi thiết bị khác, thiết bị này nhận phiên mới
        return start_session(jsonify(s.auth.public_staff(s.repos.find_staff_by_id(staff_id))), staff_id)

    def staff_list():
        return jsonify(s.staff.list())

    def staff_create():
        body = _json_body()
        return jsonify(s.staff.create(g.staff, body.get('email'), body.get('fullName'), body.get('isAdmin'), request.remote_addr)), 201

    def staff_update(staff_id):
        out = s.staff.update(g.staff, to_id(staff_id), _json_body(), request.remote_addr)
        if not out['isActive']:
            sessions.destroy_staff(out['staffId'])
        return jsonify(out)

    def staff_reset_password(staff_id):
        out = s.staff.reset_password(g.staff, to_id(staff_id), request.remote_addr)
        sessions.destroy_staff(out['staffId'])
        return jsonify(out)

    def dashboard():
        return jsonify(s.dashboard.overview())

    def metrics():
        return Response(s.dashboard.metrics_text(), mimetype='text/plain; version=0.0.4')

    def template(type):
        if type not in ('CREATE', 'PRESERVE', 'REVOKE'):
            raise AppError('E-TEMPLATE')
        return _download(write_template(type), XLSX, f"{'M.01' if type == 'CREATE' else 'M.02'}.xlsx")

    def upload():
        f = request.form
        out = s.imports.validate(g.staff, uploaded_file('file'), f.get('type'), uploaded_file('decision'), f.get('decisionNo'), f.get('decisionDate'), request.remote_addr)
        return jsonify(out), 201

    def preview(batch_id):
        return jsonify(s.imports.preview(to_id(batch_id), page=_int_or(request.args.get('page'), 1), only_errors=request.args.get('onlyErrors') == 'true'))

    def confirm(batch_id):
        out = s.imports.confirm(to_id(batch_id), g.staff, request.remote_addr)
        return jsonify(out), (202 if out.get('jobId') else 200)

    def credentials(batch_id):
        bid = to_id(batch_id)
        rows = s.accounts.initial_credentials(bid)
        s.repos.add_audit({'staffId': g.staff['staffId'], 'action': 'EXPORT_CREDENTIALS', 'target': f'import_batch {bid}', 'ip': request.remote_addr})
        return _download(write_credentials(rows), XLSX, f'tai-khoan-lo-{bid}.xlsx')

    def revocations():
        return jsonify(s.revocations.list(_filter_of(request.args)))

    def revocation(batch_id):
        return jsonify(s.revocations.detail(to_id(batch_id)))

    def send_notices(batch_id):
        return jsonify(s.revocations.request_notices(to_id(batch_id), g.staff, request.remote_addr)), 202

    def retry_notices(batch_id):
        return jsonify(s.revocations.retry_failed(to_id(batch_id), g.staff, request.remote_addr)), 202

    def job(job_id):
        return jsonify(s.jobs.get(to_id(job_id)))

    def accounts():
        return jsonify(s.accounts.search({'q': request.args.get('q'), 'status': request.args.get('status')}))

    def account(email_id):
        return jsonify(s.accounts.detail(to_id(email_id)))

    def records():
        return jsonify(s.work_records.list(_filter_of(request.args)))

    def record(record_id):
        return jsonify(s.work_records.get(to_id(record_id)))

    def export_record(record_id):
        content = s.work_records.export(to_id(record_id))
        return _download(content, XLSX, f'ho-so-{record_id}.xlsx')

    def decision(record_id):
        f = s.work_records.decision_file(to_id(record_id))
        return _download(f['buffer'], 'application/pdf', f['name'])

    return {fn.__name__: fn for fn in (login, logout, me, change_password, staff_list, staff_create, staff_update, staff_reset_password,
                                       dashboard, metrics, template, upload, preview, confirm, credentials, revocations, revocation, send_notices,
                                       retry_notices, job, accounts, account, records, record, export_record, decision)}
