"""Các ca kiểm thử bổ sung theo báo cáo final (Bảng 4.2): TC-03, 04, 05, 07, 08, 10, 11 và tác vụ bị kẹt khi worker dừng đột ngột."""
import io
from datetime import datetime, timedelta

import pytest
from openpyxl import load_workbook

from eam.config import load
from eam.util.dates import UTC, VN_TZ
from eam.worker import deletion_trigger
from tests.helpers import API, M01, M02, create_accounts, emails_of, login_client, pdf, raises_code, setup, start_revocation, student, subset, xlsx_file

# Tiêu đề cột và các dòng phía trên bảng chép đúng biểu mẫu QT.09.CNTT&TT
FORM_M01 = ['STT', 'Họ tên đầy đủ', 'CCCD', 'Email', 'Password', 'Tên', 'Họ, đệm', 'Mã sinh viên', 'Niên khoá', 'Số điện thoại liên lạc']
FORM_M02 = ['STT', 'Họ tên đầy đủ', 'Email\n(daihocyhanoi.edu.vn)', 'Mã sinh viên', 'Niên khoá']


@pytest.fixture
def env():
    return setup()


def form(title, headers, rows):
    """Tệp có phần đầu trang như biểu mẫu giấy; tiêu đề cột nằm ở dòng 5, dữ liệu từ dòng 6."""
    return xlsx_file(['TRƯỜNG ĐẠI HỌC Y HÀ NỘI'], [['ĐƠN VỊ: ......'], [title], [], headers, *rows])


def validate(env, headers, rows, type_, *decision):
    return env.services.imports.validate(env.staff, xlsx_file(headers, rows), type_, *decision)


def send(env, batch_id):
    job_id = env.services.revocations.request_notices(batch_id, env.staff)['jobId']
    env.services.worker.drain()
    return env.services.jobs.get(job_id)


def codes(preview):
    return [[e['code'] for e in r['errorDetails']] for r in preview['rows']]


class TestTepTaiLen:
    @pytest.mark.parametrize('headers, type_', [(M01, 'CREATE'), (M02, 'REVOKE')])
    def test_tc03_tep_chi_co_tieu_de(self, env, headers, type_):
        raises_code('E-ROW', validate, env, headers, [], type_)
        assert env.repos.list_batches() == []

    def test_tc04_m01_du_cot_theo_bieu_mau(self, env):
        f = form('DANH SÁCH KHỞI TẠO', FORM_M01, [[1, 'Nguyễn Văn An', '001099000001', 'khac@gmail.com', 'x', 'An', 'Nguyễn Văn', '20240001', '2024-2030', '0900000000'], ['....']])
        p = env.services.imports.validate(env.staff, f, 'CREATE')
        assert subset(p, {'total': 1, 'errorCount': 0})
        assert subset(p['rows'][0], {'row': 6, 'studentId': '20240001', 'fullName': 'Nguyễn Văn An', 'phone': '0900000000', 'email': ''})

    @pytest.mark.parametrize('type_', ['PRESERVE', 'REVOKE'])
    def test_tc04_m02_du_cot_theo_bieu_mau(self, env, type_):
        create_accounts(env, 1)
        [a] = emails_of(env)
        f = form('DANH SÁCH BẢO LƯU/THU HỒI', FORM_M02, [[1, 'Nguyễn Văn SvB', a, '20240001', '2024-2030']])
        p = env.services.imports.validate(env.staff, f, type_, pdf(), '1/QĐ', '2026-11-20')
        assert subset(p, {'total': 1, 'errorCount': 0}) and p['rows'][0]['email'] == a

    def test_tc04_tep_m01_day_du_van_bi_tu_choi_o_thu_hoi(self, env):
        raises_code('E-TEMPLATE', validate, env, FORM_M01, [[1] * 10], 'REVOKE')

    def test_tep_mau_tai_ve_va_ho_so_xuat_ra_duoc_nhan_lai(self, env):
        """Cột của mẫu M.02 và của hồ sơ xuất ra khớp với cột mà website đọc."""
        create_accounts(env, 1)
        c = login_client(env.app)
        header = [x.value for x in load_workbook(io.BytesIO(c.get(f'{API}/templates/REVOKE').data)).active[1]]
        assert header == ['STT', 'Mã sinh viên', 'Họ và tên', 'Email', 'Niên khóa']
        assert validate(env, header, [[1, '20240001', 'A', emails_of(env)[0], '2024-2030']], 'REVOKE')['errorCount'] == 0

    def test_tc05_gia_tri_dai_hon_cot(self, env):
        ok = student(1, name='N' * 100)
        ok[1] = '9' * 20
        rows = [ok, student(2, name='N' * 101), student(3), student(4)]
        rows[2][1] = '9' * 21
        rows[3][4] = '2' * 21
        p = validate(env, M01, rows, 'CREATE')
        assert codes(p) == [[], ['E-ROW'], ['E-ROW'], ['E-ROW']]
        assert 'tối đa 20 ký tự' in p['rows'][2]['errors'][0]
        assert all(len(r['fullName']) <= 100 and len(r['studentId']) <= 20 for r in p['rows'])  # lưu được vào CSDL
        long_mail = validate(env, M02, [[1, '', '', 'a' * 300 + '@daihocyhanoi.edu.vn']], 'REVOKE')
        assert codes(long_mail) == [['E-ROW']] and len(long_mail['rows'][0]['errors'][0]) <= 255

    def test_so_va_ngay_quyet_dinh_phai_hop_le(self, env):
        create_accounts(env, 1)
        row = [[1, '', '', emails_of(env)[0]]]
        for no, day in (('1' * 51, '2026-11-20'), ('1/QĐ', '2026-02-30'), ('', '2026-11-20')):
            raises_code('E-DECISION', validate, env, M02, row, 'PRESERVE', pdf(), no, day)


class TestXuLyDanhSach:
    def test_tc07_cccd_vua_duoc_dot_khac_dang_ky(self, env):
        batches = [validate(env, M01, rows, 'CREATE')['batchId'] for rows in ([student(1)], [student(2, cccd=student(1)[3]), student(3)])]
        for b in batches:
            env.services.imports.confirm(b, env.staff)
        env.services.worker.drain()
        bad, good = env.repos.all_rows(batches[1])
        assert bad['result'] == 'FAILED' and bad['failReason'].startswith('E-DUP') and '20240001' in bad['failReason']
        assert good['result'] == 'SUCCESS'
        details = env.repos.list_details(env.repos.find_record_by_batch(batches[1])['recordId'])
        assert [d['studentId'] for d in details] == [None, '20240003'] and '20240002' in details[0]['note']

    def test_tc08_tai_khoan_da_duoc_dot_khac_bao_luu(self, env):
        create_accounts(env, 1)
        row = [[1, '', '', emails_of(env)[0]]]
        batches = [validate(env, M02, row, 'PRESERVE', pdf(), '1/QĐ', '2026-11-20')['batchId'] for _ in range(2)]
        for b in batches:
            env.services.imports.confirm(b, env.staff)
        env.services.worker.drain()
        first, second = (env.repos.all_rows(b)[0] for b in batches)
        assert first['result'] == 'SUCCESS'
        assert second['result'] == 'FAILED' and second['failReason'].startswith('E-STATE') and 'Đã bảo lưu' in second['failReason']


class TestThuHoi:
    def test_tc10_mot_tai_khoan_trong_hai_dot(self, env):
        create_accounts(env, 2)
        a, b = emails_of(env)
        one, two = start_revocation(env, [a]), start_revocation(env, [a, b])
        send(env, one)
        env.clock.now += timedelta(days=9)
        job = send(env, two)
        assert subset(job, {'status': 'DONE', 'succeeded': 1, 'failed': 1, 'warning': None}) and '31/12/2026' in job['errors'][0]['message']
        assert [m['to'] for m in env.mailer.sent] == [a, b]  # mỗi tài khoản đúng một thư
        assert env.repos.find_account_by_address(a)['scheduledDeletionDate'] == '2026-12-31'  # không bị dời
        assert [i['canRetry'] for i in env.services.revocations.detail(two)['items']] == [False, False]
        raises_code('E-NOT-FOUND', env.services.revocations.retry_failed, two, env.staff)  # không phải thư lỗi cần gửi lại

    def test_tc11_gui_sang_som_gio_viet_nam(self, env):
        create_accounts(env, 1)
        env.clock.now = datetime(2026, 12, 1, 6, 30, tzinfo=VN_TZ)
        send(env, start_revocation(env, emails_of(env)))
        assert '31/12/2026' in env.mailer.sent[0]['text']
        env.clock.now = datetime(2026, 12, 30, 23, 59, tzinfo=VN_TZ)
        assert env.services.deletion.run_daily()['total'] == 0
        env.clock.now = datetime(2026, 12, 31, 1, 0, tzinfo=VN_TZ)
        assert env.services.deletion.run_daily()['succeeded'] == 1

    def test_lich_xoa_01_gio_viet_nam(self):
        nxt = deletion_trigger(load({})).get_next_fire_time(None, datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
        assert nxt == datetime(2026, 12, 31, 1, 0, tzinfo=VN_TZ)

    def test_pl01_co_quyet_dinh_va_thong_tin_ho_tro(self, env):
        create_accounts(env, 2)
        a, b = emails_of(env)
        p = validate(env, M02, [[1, '', '', a]], 'REVOKE', pdf(), '123/QĐ-ĐHYHN', '2026-11-20')
        env.services.imports.confirm(p['batchId'], env.staff)
        send(env, p['batchId'])
        send(env, start_revocation(env, [b]))
        with_decision, without = (m['text'] for m in env.mailer.sent)
        assert 'Quyết định số 123/QĐ-ĐHYHN ngày 20/11/2026' in with_decision
        assert 'Quyết định' not in without
        assert all('support@hmu.edu.vn' in t and 'Phòng 320' in t for t in (with_decision, without))

    def test_uc05_xac_nhan_va_gui_lien_tiep_qua_api(self, env):
        """Nút "Xác nhận và gửi thông báo PL.01" gọi confirm rồi notifications."""
        create_accounts(env, 1)
        p = validate(env, M02, [[1, '', '', emails_of(env)[0]]], 'REVOKE')
        c = login_client(env.app)
        assert c.post(f'{API}/imports/{p["batchId"]}/confirm').json == {'status': 'NOTICE_PENDING'}
        r = c.post(f'{API}/revocations/{p["batchId"]}/notifications')
        assert r.status_code == 202 and r.json['jobId']


class Killed(BaseException):
    """Giả lập tiến trình worker bị tắt: không đi qua các khối except Exception."""


class TestWorkerDungDotNgot:
    def run_killed_then_resumed(self, env, monkeypatch, target, name, nth):
        """Worker cũ chết ở lần gọi thứ nth; worker mới nhận khóa rồi chạy tiếp."""
        real, calls = getattr(target, name), []

        def wrapper(*args, **kwargs):
            calls.append(args)
            if len(calls) == nth:
                raise Killed
            return real(*args, **kwargs)

        monkeypatch.setattr(target, name, wrapper)
        with pytest.raises(Killed):
            env.services.worker.tick()
        monkeypatch.setattr(target, name, real)
        assert [j['status'] for j in env.repos.list_active_jobs()] == ['RUNNING']
        env.repos._leased = False  # khóa được nhả khi tiến trình cũ dừng
        env.services.worker.tick()
        assert env.repos.list_active_jobs() == []

    @pytest.mark.parametrize('name', ['create_account', 'preserve_account'])
    def test_khoi_tao_bao_luu_chay_tiep(self, env, monkeypatch, name):
        if name == 'create_account':
            p = validate(env, M01, [student(i) for i in (1, 2, 3)], 'CREATE')
        else:
            create_accounts(env, 3)
            p = validate(env, M02, [[1, '', '', e] for e in emails_of(env)], 'PRESERVE', pdf(), '1/QĐ', '2026-11-20')
        env.services.imports.confirm(p['batchId'], env.staff)
        self.run_killed_then_resumed(env, monkeypatch, env.gateway, name, 2)
        assert [r['result'] for r in env.repos.all_rows(p['batchId'])] == ['SUCCESS'] * 3
        assert len(emails_of(env)) == len(env.gateway.accounts) == 3
        assert len(env.repos.list_details(env.repos.find_record_by_batch(p['batchId'])['recordId'])) == 3

    def test_gui_thu_chay_tiep_khong_gui_lai_thu_da_gui(self, env, monkeypatch):
        create_accounts(env, 3)
        b = start_revocation(env, emails_of(env))
        job_id = env.services.revocations.request_notices(b, env.staff)['jobId']
        self.run_killed_then_resumed(env, monkeypatch, env.mailer, 'send', 2)
        assert sorted(m['to'] for m in env.mailer.sent) == emails_of(env)
        assert subset(env.services.jobs.get(job_id), {'status': 'DONE', 'total': 3, 'succeeded': 3, 'failed': 0})

    def test_xoa_chay_tiep(self, env, monkeypatch):
        create_accounts(env, 3)
        send(env, start_revocation(env, emails_of(env)))
        env.clock.now += timedelta(days=30)
        real, calls = env.gateway.delete_account, []

        def dying(address):
            calls.append(address)
            if len(calls) == 2:
                raise Killed
            return real(address)

        monkeypatch.setattr(env.gateway, 'delete_account', dying)
        with pytest.raises(Killed):
            env.services.deletion.run_daily()
        env.services.worker.tick()
        job = env.repos.s['jobs'][-1]
        assert subset(job, {'jobType': 'DELETE_ACCOUNTS', 'status': 'DONE', 'total': 3, 'succeeded': 3, 'failed': 0})
        assert env.gateway.accounts == {}
