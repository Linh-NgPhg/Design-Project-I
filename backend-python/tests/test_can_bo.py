"""Quản lý cán bộ, đổi mật khẩu và người xử lý trong hồ sơ công việc."""
import io

import pytest
from openpyxl import load_workbook

from tests.helpers import API, M02, create_accounts, emails_of, login_client, pdf, setup, subset, xlsx_file

EMAIL = 'canbo@daihocyhanoi.edu.vn'
NEW = {'email': ' Moi@daihocyhanoi.edu.vn', 'fullName': 'Trần  Thị Mới'}


@pytest.fixture
def env():
    return setup()


def login(env, email, password):
    c = env.app.test_client()
    return c, c.post(f'{API}/auth/login', json={'email': email, 'password': password})


def change(c, current, new):
    return c.post(f'{API}/auth/change-password', json={'currentPassword': current, 'newPassword': new})


def add_staff(env, password='MatKhau2026', **extra):
    """Quản trị viên thêm cán bộ, cán bộ đăng nhập và đổi mật khẩu tạm; trả (quản trị viên, cán bộ, staffId)."""
    admin = login_client(env.app)
    out = admin.post(f'{API}/staff', json={**NEW, **extra}).json
    c, _ = login(env, out['email'], out['temporaryPassword'])
    assert change(c, out['temporaryPassword'], password).status_code == 200
    return admin, c, out['staffId']


def actions(env):
    return [a['action'] for a in env.repos.s['audit']]


class TestThemCanBo:
    def test_them_va_buoc_doi_mat_khau_tam(self, env):
        admin = login_client(env.app)
        r = admin.post(f'{API}/staff', json=NEW)
        assert r.status_code == 201
        assert subset(r.json, {'email': 'moi@daihocyhanoi.edu.vn', 'fullName': 'Trần Thị Mới', 'isAdmin': False, 'isActive': True, 'mustChangePassword': True})
        temp = r.json['temporaryPassword']
        c, res = login(env, 'moi@daihocyhanoi.edu.vn', temp)
        assert res.json['mustChangePassword'] is True
        blocked = c.get(f'{API}/accounts')
        assert blocked.status_code == 403 and blocked.json['error']['code'] == 'E-PASSWORD-CHANGE'
        assert c.get(f'{API}/auth/me').status_code == 200
        assert change(c, temp, 'MatKhau2026').json['mustChangePassword'] is False
        assert c.get(f'{API}/accounts').status_code == 200
        assert login(env, 'moi@daihocyhanoi.edu.vn', temp)[1].status_code == 401

    def test_khong_lo_mat_khau(self, env):
        admin = login_client(env.app)
        temp = admin.post(f'{API}/staff', json=NEW).json['temporaryPassword']
        body = admin.get(f'{API}/staff').get_data(as_text=True)
        assert 'assword"' not in body.replace('"mustChangePassword"', '') and 'Hash' not in body
        assert temp not in repr(env.repos.s)

    @pytest.mark.parametrize('bad', [{'email': 'khong-phai-email'}, {'email': 'a' * 100 + '@x.vn'}, {'email': EMAIL}, {'email': None}, {'fullName': '  '}, {'fullName': 'N' * 101}])
    def test_du_lieu_sai(self, env, bad):
        r = login_client(env.app).post(f'{API}/staff', json={**NEW, **bad})
        assert r.status_code == 422 and r.json['error']['code'] == 'E-INPUT'
        assert len(env.repos.s['staff']) == 1


class TestPhanQuyen:
    def test_can_bo_thuong_khong_quan_ly_duoc_can_bo(self, env):
        _, c, staff_id = add_staff(env)
        calls = [c.get(f'{API}/staff'), c.post(f'{API}/staff', json=NEW), c.patch(f'{API}/staff/{staff_id}', json={'isAdmin': True}),
                 c.post(f'{API}/staff/1/reset-password')]
        assert [r.status_code for r in calls] == [403] * 4
        assert actions(env).count('ACCESS_DENIED') == 4
        assert env.app.test_client().get(f'{API}/staff').status_code == 401

    def test_khoa_thi_bi_dang_xuat_mo_khoa_thi_vao_lai(self, env):
        admin, c, staff_id = add_staff(env)
        assert admin.patch(f'{API}/staff/{staff_id}', json={'isActive': False}).json['isActive'] is False
        assert c.get(f'{API}/accounts').status_code == 401
        assert login(env, 'moi@daihocyhanoi.edu.vn', 'MatKhau2026')[1].json['error']['code'] == 'E-AUTH'
        admin.patch(f'{API}/staff/{staff_id}', json={'isActive': True})
        assert c.get(f'{API}/accounts').status_code == 401  # phiên cũ không sống lại
        assert login(env, 'moi@daihocyhanoi.edu.vn', 'MatKhau2026')[1].status_code == 200

    def test_khong_tu_khoa_hay_tu_bo_quyen(self, env):
        admin = login_client(env.app)
        for r in (admin.patch(f'{API}/staff/1', json={'isActive': False}), admin.patch(f'{API}/staff/1', json={'isAdmin': False}),
                  admin.post(f'{API}/staff/1/reset-password')):
            assert r.status_code == 422
        assert admin.get(f'{API}/staff').json[0]['isAdmin'] is True

    def test_cap_va_bo_quyen_quan_tri(self, env):
        admin, c, staff_id = add_staff(env)
        admin.patch(f'{API}/staff/{staff_id}', json={'isAdmin': True})
        assert c.get(f'{API}/staff').status_code == 200
        assert c.patch(f'{API}/staff/1', json={'isAdmin': False}).status_code == 200
        assert admin.get(f'{API}/staff').status_code == 403

    def test_thay_doi_khong_hop_le(self, env):
        admin, _, staff_id = add_staff(env)
        assert admin.patch(f'{API}/staff/{staff_id}', json={'passwordHash': 'x', 'isAdmin': 'true'}).status_code == 422
        assert admin.patch(f'{API}/staff/99', json={'isActive': False}).status_code == 404


class TestMatKhau:
    @pytest.mark.parametrize('current, new, part', [
        ('sai', 'MatKhau2026', 'hiện tại không đúng'), ('Passw0rd!', 'Ngan1', 'ít nhất 8'), ('Passw0rd!', 'khongcohoa1', 'chữ hoa'),
        ('Passw0rd!', 'KhongCoSo', 'chữ số'), ('Passw0rd!', 'Passw0rd!', 'phải khác'), ('Passw0rd!', 'Aa1' + 'x' * 70, 'quá dài'), (None, None, 'hiện tại')])
    def test_tu_choi(self, env, current, new, part):
        c = login_client(env.app)
        r = change(c, current, new)
        assert r.status_code == 422 and part in r.json['error']['message']
        assert login(env, EMAIL, 'Passw0rd!')[1].status_code == 200

    def test_doi_mat_khau_dang_xuat_thiet_bi_khac(self, env):
        here, other = login_client(env.app), login_client(env.app)
        assert change(here, 'Passw0rd!', 'MatKhau2026').status_code == 200
        assert here.get(f'{API}/accounts').status_code == 200
        assert other.get(f'{API}/accounts').status_code == 401
        assert login(env, EMAIL, 'Passw0rd!')[1].status_code == 401
        assert login(env, EMAIL, 'MatKhau2026')[1].status_code == 200
        assert 'CHANGE_PASSWORD' in actions(env)

    def test_cap_lai_mat_khau(self, env):
        admin, c, staff_id = add_staff(env)
        temp = admin.post(f'{API}/staff/{staff_id}/reset-password').json['temporaryPassword']
        assert c.get(f'{API}/accounts').status_code == 401
        assert login(env, 'moi@daihocyhanoi.edu.vn', 'MatKhau2026')[1].status_code == 401
        assert login(env, 'moi@daihocyhanoi.edu.vn', temp)[1].json['mustChangePassword'] is True
        assert change(env.app.test_client(), temp, 'MatKhau2026').status_code == 401  # chưa đăng nhập


def test_ho_so_hien_nguoi_tai_va_nguoi_xac_nhan(env):
    """Hồ sơ hiện đúng tên khi người tải lên và người xác nhận khác nhau."""
    _, c, staff_id = add_staff(env)
    create_accounts(env, 1)
    p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', emails_of(env)[0]]]), 'PRESERVE', pdf(), '1/QĐ', '2026-11-20')
    env.services.imports.confirm(p['batchId'], {'staffId': staff_id})
    env.services.worker.drain()
    rec = c.get(f'{API}/work-records?type=PRESERVE').json[0]
    assert subset(rec, {'uploadedByName': 'Cán bộ Thử', 'confirmedByName': 'Trần Thị Mới'})
    assert c.get(f'{API}/work-records/{rec["recordId"]}').json['confirmedAt'].startswith('2026-12-01')
    ws = load_workbook(io.BytesIO(c.get(f'{API}/work-records/{rec["recordId"]}/export').data)).active
    assert [x[-1].value for x in ws.iter_rows()] == ['Người xử lý', 'Trần Thị Mới']
