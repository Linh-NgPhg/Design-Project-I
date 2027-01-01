"""Webmail mô phỏng (đóng vai hệ thống email Trường) và việc nối với website quản lý qua Admin API thật (EmailSystemAdapter)."""
import io

import pytest
from openpyxl import load_workbook

from eam.integration.email_system_adapter import EmailSystemAdapter
from eam.integration.mail_senders import SchoolApiMailSender
from tests.helpers import API, create_accounts, emails_of, login_client, setup, start_revocation
from webmail_sim.app import create_app
from webmail_sim.store import MailStore

TOKEN = 'test-token'


@pytest.fixture()
def world():
    """Website quản lý dùng adapter thật, gọi sang webmail mô phỏng qua test client (không cần mạng)."""
    store = MailStore(':memory:')
    webmail = create_app(store, TOKEN, 'secret')
    api = webmail.test_client()

    def fetch(url, method, headers, body):
        return api.open(url.replace('http://sim', ''), method=method, headers=headers, data=body).status_code

    gateway = EmailSystemAdapter('http://sim/admin-api', TOKEN, fetch_impl=fetch)
    mailer = SchoolApiMailSender('http://sim/admin-api', TOKEN, 'no-reply@daihocyhanoi.edu.vn', fetch_impl=fetch)
    env = setup(gateway=gateway, mailer=mailer)
    yield env, webmail
    store.close()


def creds(env, batch_id):
    return {c['emailAddress']: c['initialPassword'] for c in env.services.accounts.initial_credentials(batch_id)}


def login(webmail, email, pw):
    c = webmail.test_client()
    r = c.post('/dang-nhap', data={'email': email, 'password': pw})
    return c, r


@pytest.fixture()
def bare_app():
    store = MailStore(':memory:')
    yield create_app(store, TOKEN)
    store.close()


def test_admin_api_can_token(bare_app):
    app = bare_app
    assert app.test_client().put('/admin-api/accounts/a.b24@daihocyhanoi.edu.vn', json={}).status_code == 401


def test_khoi_tao_dang_nhap_doi_mat_khau_lan_dau(world):
    env, webmail = world
    b = create_accounts(env, 1)
    (email, pw), = creds(env, b).items()
    assert pw == env.repos.find_account_by_address(email)['studentId']   # mật khẩu ban đầu = mã sinh viên
    c, r = login(webmail, email, 'sai-mat-khau')
    assert 'không đúng' in r.get_data(as_text=True)
    c, r = login(webmail, email, pw)
    assert r.headers['Location'].endswith('/doi-mat-khau')          # lần đầu bắt đổi mật khẩu
    assert c.get('/hop-thu').headers['Location'].endswith('/doi-mat-khau')
    r = c.post('/doi-mat-khau', data={'current': pw, 'new': 'yeu', 'again': 'yeu'})
    assert 'ít nhất 8 ký tự' in r.get_data(as_text=True)
    r = c.post('/doi-mat-khau', data={'current': pw, 'new': 'MatKhau2025', 'again': 'MatKhau2025'})
    assert r.status_code == 302
    inbox = c.get('/hop-thu', follow_redirects=True).get_data(as_text=True)
    assert 'Chào mừng' in inbox
    assert login(webmail, email, pw)[1].status_code == 200            # mật khẩu ban đầu hết hiệu lực
    assert login(webmail, email, 'MatKhau2025')[1].headers['Location'].endswith('/hop-thu')


def test_bao_luu_chan_dang_nhap(world):
    env, webmail = world
    b = create_accounts(env, 1)
    (email, pw), = creds(env, b).items()
    c, _ = login(webmail, email, pw)
    from tests.helpers import M02, pdf, xlsx_file
    p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', email]]), 'PRESERVE', pdf(), '01/QD', '2026-12-01')
    env.services.imports.confirm(p['batchId'], env.staff)
    env.services.worker.drain()
    assert c.get('/hop-thu').headers['Location'].endswith('/dang-nhap')  # phiên đang mở bị đá ra
    assert 'bảo lưu' in login(webmail, email, pw)[1].get_data(as_text=True)


def test_thu_hoi_thu_pl01_vao_hop_thu_roi_xoa(world):
    env, webmail = world
    b = create_accounts(env, 2)
    cred = creds(env, b)
    emails = emails_of(env)
    rb = start_revocation(env, emails)
    env.services.revocations.request_notices(rb, env.staff)
    env.services.worker.drain()
    c, _ = login(webmail, emails[0], cred[emails[0]])
    c.post('/doi-mat-khau', data={'current': cred[emails[0]], 'new': 'MatKhau2025', 'again': 'MatKhau2025'})
    inbox = c.get('/hop-thu', follow_redirects=True).get_data(as_text=True)
    assert 'PL.01' in inbox and 'thông báo thu hồi' in inbox              # vẫn đăng nhập được để sao lưu
    env.services.deletion.run_daily('2026-12-31')
    assert c.get('/hop-thu').headers['Location'].endswith('/dang-nhap')
    assert 'không tồn tại' in login(webmail, emails[0], 'MatKhau2025')[1].get_data(as_text=True)


def test_thu_toi_nguoi_khong_ton_tai_la_gui_loi(bare_app):
    app = bare_app
    r = app.test_client().post('/admin-api/messages', json={'to': 'x.y24@daihocyhanoi.edu.vn', 'subject': 's', 'text': 't'},
                               headers={'Authorization': f'Bearer {TOKEN}'})
    assert r.status_code == 404


def test_tai_danh_sach_tai_khoan_kem_mat_khau(world):
    env, _ = world
    b = create_accounts(env, 2)
    client = login_client(env.app)
    r = client.get(f'{API}/imports/{b}/credentials')
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.data)).active
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=2, max_row=3)]
    assert {row[4]: row[5] for row in rows} == creds(env, b)
    assert any(a['action'] == 'EXPORT_CREDENTIALS' for a in env.repos.s['audit'])


def test_trang_tai_khoan(world):
    env, webmail = world
    b = create_accounts(env, 1)
    (email, pw), = creds(env, b).items()
    c, _ = login(webmail, email, pw)
    c.post('/doi-mat-khau', data={'current': pw, 'new': 'MatKhau2025', 'again': 'MatKhau2025'})
    html = c.get('/tai-khoan').get_data(as_text=True)
    assert email in html and 'Đang hoạt động' in html and 'mô phỏng' in html


def test_tao_lai_tai_khoan_chua_dang_nhap_nhan_mat_khau_moi(bare_app):
    """Worker dừng giữa lúc tạo tài khoản rồi chạy lại: mật khẩu trong danh sách của cán bộ phải đăng nhập được."""
    email, headers = 'an.nv24@daihocyhanoi.edu.vn', {'Authorization': f'Bearer {TOKEN}'}

    def put(pw):
        return bare_app.test_client().put(f'/admin-api/accounts/{email}', json={'studentId': '20240001', 'initialPassword': pw}, headers=headers).status_code

    def first_page(pw):
        return login(bare_app, email, pw)[1].headers.get('Location', '')

    assert put('Cu2345678a') == 201 and put('Moi345678a') == 200
    assert not first_page('Cu2345678a') and 'doi-mat-khau' in first_page('Moi345678a')


def test_bao_luu_roi_thu_hoi_van_doc_duoc_pl01(world):
    env, webmail = world
    (email, pw), = creds(env, create_accounts(env, 1)).items()
    from tests.helpers import M02, pdf, xlsx_file
    p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', email]]), 'PRESERVE', pdf(), '01/QD', '2026-12-01')
    env.services.imports.confirm(p['batchId'], env.staff)
    env.services.worker.drain()
    assert 'bảo lưu' in login(webmail, email, pw)[1].get_data(as_text=True)
    env.services.revocations.request_notices(start_revocation(env, [email]), env.staff)
    env.services.worker.drain()
    c, r = login(webmail, email, pw)
    assert r.status_code == 302 and 'Chờ xóa' in c.get('/tai-khoan').get_data(as_text=True)


def test_dia_chi_da_co_tren_he_thong_email_thi_cap_dia_chi_khac(world):
    """Hộp thư có từ trước khi dùng website: sinh viên mới trùng tên phải nhận địa chỉ kế tiếp, không dùng chung hộp thư (DR-02)."""
    env, webmail = world
    env.gateway.create_account('an.nv24@daihocyhanoi.edu.vn', 'Nguyễn Văn An', '20239999', '20239999')
    b = create_accounts(env, 1, [[1, '20240001', 'Nguyễn Văn An', '001099000001', '2024-2030', '']])
    (email, pw), = creds(env, b).items()
    assert email != 'an.nv24@daihocyhanoi.edu.vn'
    assert login(webmail, email, pw)[1].headers['Location'].endswith('/doi-mat-khau')
    assert login(webmail, 'an.nv24@daihocyhanoi.edu.vn', '20239999')[1].status_code == 302  # chủ cũ không bị ảnh hưởng
