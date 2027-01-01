"""Test hồi quy cho các lỗi tìm thấy khi rà soát: thu hồi nhầm người, thông tin sinh viên cũ, gửi lại thư lỗi sau khi đợt hoàn tất,
thông báo lỗi, bộ lọc ngày và công thức trong tệp Excel."""
import io

import pytest
from openpyxl import Workbook, load_workbook

from eam.middleware.upload import UploadedFile
from tests.helpers import API, M01, M02, create_accounts, emails_of, login_client, pdf, setup, start_revocation, xlsx_file


@pytest.fixture
def env():
    return setup()


@pytest.mark.parametrize('type_', ['PRESERVE', 'REVOKE'])
def test_tc05_email_va_ma_sinh_vien_khac_nguoi(env, type_):
    create_accounts(env, 2)
    a, b = (env.repos.find_account_by_address(e) for e in emails_of(env))
    extra = (pdf(), '1/QĐ', '2026-11-20') if type_ == 'PRESERVE' else ()
    rows = [[1, b['studentId'], '', a['emailAddress']], [2, b['studentId'], '', b['emailAddress']]]
    p = env.services.imports.validate(env.staff, xlsx_file(M02, rows), type_, *extra)
    assert p['errorCount'] == 1
    assert a['studentId'] in p['rows'][0]['errors'][0] and b['studentId'] in p['rows'][0]['errors'][0]
    assert p['rows'][1]['errors'] == []


def test_tc07_tai_lai_danh_sach_da_sua_sau_khi_tao_loi(env):
    env.gateway.down = True
    create_accounts(env, 1, [[1, '20249999', 'Nguyễn Văn Sai', '001099000111', '2024-2030', '0900000000']])
    env.gateway.down = False
    create_accounts(env, 1, [[1, '20249999', 'Trần Thị Đúng', '001099000222', '2025-2031', '0911111111']])
    acc, = env.repos.search_accounts({})
    assert (acc['fullName'], acc['cccd'], acc['academicYear'], acc['phone']) == ('Trần Thị Đúng', '001099000222', '2025-2031', '0911111111')
    create_accounts(env, 1, [[1, '20248888', 'Lê Văn Chủ', '001099000111', '2024-2030', '']])  # CCCD sai trước đó không còn bị giữ


def test_tc10_gui_lai_thu_loi_khi_dot_da_hoan_tat(env):
    create_accounts(env, 3)
    emails = emails_of(env)
    batch_id = start_revocation(env, emails)
    env.mailer.fail_for.add(emails[1])
    env.services.revocations.request_notices(batch_id, env.staff)
    env.services.worker.drain()
    env.services.deletion.run_daily('2026-12-31')
    assert env.repos.get_batch(batch_id)['status'] == 'COMPLETED'
    # gửi lại vẫn lỗi: đợt giữ trạng thái hoàn tất
    env.services.revocations.retry_failed(batch_id, env.staff)
    env.services.worker.drain()
    assert env.repos.get_batch(batch_id)['status'] == 'COMPLETED'
    # gửi lại thành công: tài khoản chờ xóa, đợt mở lại rồi hoàn tất khi xóa xong
    env.mailer.fail_for.clear()
    job_id = env.services.revocations.retry_failed(batch_id, env.staff)['jobId']
    env.services.worker.drain()
    assert env.services.jobs.get(job_id)['status'] == 'DONE'
    assert env.repos.find_account_by_address(emails[1])['status'] == 'PENDING_DELETION'
    assert env.repos.get_batch(batch_id)['status'] == 'NOTICE_SENT'
    env.services.deletion.run_daily('2026-12-31')
    assert env.repos.get_batch(batch_id)['status'] == 'COMPLETED'


def test_tc10_thong_bao_thu_loi_khong_co_chi_tiet_ky_thuat(env):
    create_accounts(env, 1)
    env.mailer.fail_for.update(emails_of(env))
    job_id = env.services.revocations.request_notices(start_revocation(env, emails_of(env)), env.staff)['jobId']
    env.services.worker.drain()
    job = env.services.jobs.get(job_id)
    assert 'smtp_error' not in job['errors'][0]['message'] and 'Gửi lại thư lỗi' in job['errors'][0]['message']
    assert 'Gửi lại thư lỗi' in job['warning']['message']


@pytest.mark.parametrize('path', ['/work-records?from=abc', '/work-records?to=2026-13-45', '/revocations?from=2026-02-30'])
def test_loc_theo_ngay_khong_hop_le(env, path):
    assert login_client(env.app).get(API + path).status_code == 422


def test_tc14_du_lieu_bat_dau_bang_dau_bang_khong_thanh_cong_thuc(env):
    wb = Workbook()
    wb.active.append(M01)
    wb.active.append([1, '20240008', 'x', '001099000118', '2024-2030', ''])
    wb.active['C2'].value = '=HYPERLINK("http://x","An")'
    wb.active['C2'].data_type = 's'
    out = io.BytesIO()
    wb.save(out)
    p = env.services.imports.validate(env.staff, UploadedFile('a.xlsx', out.getvalue()), 'CREATE')
    env.services.imports.confirm(p['batchId'], env.staff)
    env.services.worker.drain()
    record = env.repos.find_record_by_batch(p['batchId'])
    cell = load_workbook(io.BytesIO(env.services.work_records.export(record['recordId']))).active['C2']
    assert cell.data_type == 's' and cell.value.startswith('=HYPERLINK')


def test_dang_nhap_thieu_mat_khau_van_ghi_nhat_ky(env):
    r = env.app.test_client().post(f'{API}/auth/login', json={'email': 'canbo@daihocyhanoi.edu.vn', 'password': ''})
    assert r.status_code == 401 and env.repos.s['audit'][-1]['action'] == 'LOGIN_FAILED'


def test_tc14_tep_xuat_dung_nhan_tieng_viet(env):
    record = env.repos.find_record_by_batch(create_accounts(env, 1))
    ws = load_workbook(io.BytesIO(env.services.work_records.export(record['recordId']))).active
    row = dict(zip([c.value for c in ws[1]], [c.value for c in ws[2]], strict=True))
    assert (row['Thao tác'], row['Kết quả']) == ('Khởi tạo tài khoản', 'Thành công')
