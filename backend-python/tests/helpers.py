import io
import tempfile
from datetime import datetime
from types import SimpleNamespace

import pytest
from openpyxl import Workbook

from eam.app import create_app
from eam.config import load
from eam.container import build_services
from eam.errors import AppError
from eam.integration.mail_senders import MockMailSender
from eam.integration.mock_email_system_adapter import MockEmailSystemAdapter
from eam.middleware.upload import UploadedFile
from eam.repositories.memory_repos import MemoryRepos
from eam.util.dates import UTC

API = '/api/v1'
M01 = ['STT', 'Mã sinh viên', 'Họ và tên', 'CCCD', 'Niên khóa', 'Số điện thoại']
M02 = ['STT', 'Mã sinh viên', 'Họ và tên', 'Email']
_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'


def make_xlsx(headers, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = 'S'
    ws.append(headers)
    for r in rows:
        ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def student(i, name=None, cccd=None):
    return [i, f'2024{i:04d}', name or f'Nguyễn Văn Sv{_LETTERS[i % 26]}', cccd or f'001099{i:06d}', '2024-2030', '0900000000']


def setup(repos=None, max_upload_bytes=None, frontend_dist=None, gateway=None, mailer=None):
    repos = repos or MemoryRepos()
    gateway = gateway or MockEmailSystemAdapter()
    mailer = mailer or MockMailSender()
    cfg = load({})
    cfg.file_storage_path = tempfile.mkdtemp(prefix='eam-')
    cfg.max_upload_bytes = max_upload_bytes or 1024 * 1024
    clock = SimpleNamespace(now=datetime(2026, 12, 1, 9, 0, tzinfo=UTC))
    services = build_services(repos, gateway, mailer, cfg, clock=lambda: clock.now)
    staff_id = repos.create_staff({'email': 'canbo@daihocyhanoi.edu.vn', 'passwordHash': services.auth.hash('Passw0rd!'), 'fullName': 'Cán bộ Thử', 'isAdmin': True})
    app = create_app(services, frontend_dist=frontend_dist or tempfile.mkdtemp(prefix='eam-nodist-') + '/none')
    return SimpleNamespace(repos=repos, gateway=gateway, mailer=mailer, cfg=cfg, clock=clock, services=services, app=app,
                           staff={'staffId': staff_id}, staff_id=staff_id)


def login_client(app):
    client = app.test_client()
    r = client.post(f'{API}/auth/login', json={'email': 'canbo@daihocyhanoi.edu.vn', 'password': 'Passw0rd!'})
    assert r.status_code == 200
    return client


def pdf():
    return UploadedFile('QD.pdf', b'%PDF-1.4 test')


def xlsx_file(headers, rows, name='ds.xlsx'):
    return UploadedFile(name, make_xlsx(headers, rows))


def upload(client, type_=None, file=None, decision=None, **fields):
    """Gửi multipart/form-data tới POST /imports. file, decision là (bytes, tên tệp)."""
    data = dict(fields)
    if type_ is not None:
        data['type'] = type_
    if file is not None:
        data['file'] = (io.BytesIO(file[0]), file[1])
    if decision is not None:
        data['decision'] = (io.BytesIO(decision[0]), decision[1])
    return client.post(f'{API}/imports', data=data, content_type='multipart/form-data')


def create_accounts(env, n, rows_override=None):
    """Tải, xác nhận và chạy hết job tạo tài khoản cho n sinh viên; trả batchId."""
    rows = rows_override or [student(i + 1) for i in range(n)]
    p = env.services.imports.validate(env.staff, xlsx_file(M01, rows), 'CREATE')
    if p['errorCount']:
        raise AssertionError('preview lỗi ' + repr([r for r in p['rows'] if r['errors']]))
    env.services.imports.confirm(p['batchId'], env.staff)
    env.services.worker.drain()
    return p['batchId']


def emails_of(env):
    return sorted(a['emailAddress'] for a in env.repos.search_accounts({}))


def start_revocation(env, emails, decision=None):
    rows = [[i + 1, '', '', e] for i, e in enumerate(emails)]
    p = env.services.imports.validate(env.staff, xlsx_file(M02, rows), 'REVOKE', decision)
    if p['errorCount']:
        raise AssertionError('preview lỗi ' + repr(p['rows']))
    env.services.imports.confirm(p['batchId'], env.staff)
    return p['batchId']


def raises_code(code, fn, *args, **kwargs):
    with pytest.raises(AppError) as ei:
        fn(*args, **kwargs)
    assert ei.value.code == code, f'mong đợi {code}, nhận {ei.value.code}: {ei.value.detail}'
    return ei.value


def subset(actual, expected):
    """So khớp một phần các khóa của dict (một tầng)."""
    return all(actual.get(k) == v for k, v in expected.items())
