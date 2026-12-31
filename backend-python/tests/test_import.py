import time

import pytest

from eam.middleware.upload import UploadedFile
from tests.helpers import M01, M02, create_accounts, emails_of, raises_code, setup, student, subset, xlsx_file


@pytest.fixture
def env():
    return setup()


class TestKiemTraTepTaiLen:  # FR-01, FR-02
    def test_tc01_tep_m01_hop_le(self, env):
        p = env.services.imports.validate(env.staff, xlsx_file(M01, [student(i + 1) for i in range(10)]), 'CREATE')
        assert subset(p, {'status': 'VALIDATED', 'total': 10, 'valid': 10, 'errorCount': 0})
        assert len(p['rows']) == 10

    def test_tc02_tep_sai_dinh_dang_khong_tao_dot(self, env):
        raises_code('E-FILE-FORMAT', env.services.imports.validate, env.staff, UploadedFile('ds.pdf', b'x'), 'CREATE')
        assert env.repos.list_batches() == []

    def test_tc02b_khong_co_tep_hoac_xlsx_hong(self, env):
        raises_code('E-FILE-FORMAT', env.services.imports.validate, env.staff, None, 'CREATE')
        raises_code('E-FILE-FORMAT', env.services.imports.validate, env.staff, UploadedFile('a.xlsx', 'không phải excel'.encode()), 'CREATE')

    def test_tc03_bien_dung_luong(self, env):
        f = xlsx_file(M01, [student(1)])
        env.cfg.max_upload_bytes = f.size
        assert env.services.imports.validate(env.staff, f, 'CREATE')
        env.cfg.max_upload_bytes = f.size - 1
        raises_code('E-FILE-SIZE', env.services.imports.validate, env.staff, f, 'CREATE')

    def test_tc04_thieu_cot_bat_buoc_neu_ten_cot(self, env):
        f = xlsx_file(['STT', 'Mã sinh viên', 'Họ và tên', 'Niên khóa'], [[1, '20240001', 'Nguyễn Văn A', '2024-2030']])
        e = raises_code('E-COLUMN', env.services.imports.validate, env.staff, f, 'CREATE')
        assert e.extra == {'column': 'CCCD'}

    def test_e_template_khi_sai_mau(self, env):
        raises_code('E-TEMPLATE', env.services.imports.validate, env.staff, xlsx_file(M02, [[1, 'a', 'b', 'a.nv24@daihocyhanoi.edu.vn']]), 'CREATE')
        raises_code('E-TEMPLATE', env.services.imports.validate, env.staff, xlsx_file(M01, [student(1)]), 'REVOKE')

    def test_tc05_cccd_trung_trong_mot_tep(self, env):
        p = env.services.imports.validate(env.staff, xlsx_file(M01, [student(1), student(2, cccd=student(1)[3])]), 'CREATE')
        assert p['errorCount'] == 1
        assert p['rows'][1]['errorDetails'][0]['code'] == 'E-DUP'

    def test_tc06_sinh_vien_da_co_tai_khoan(self, env):
        create_accounts(env, 1)
        p = env.services.imports.validate(env.staff, xlsx_file(M01, [student(1), student(2)]), 'CREATE')
        assert p['errorCount'] == 1
        assert p['rows'][0]['errorDetails'][0]['code'] == 'E-EXISTS'
        assert p['rows'][1]['errors'] == []

    def test_tc07_cccd_sai_do_dai(self, env):
        rows = [student(1, cccd='12345678901'), student(2, cccd='123456789012'), student(3, cccd='1234567890123')]
        p = env.services.imports.validate(env.staff, xlsx_file(M01, rows), 'CREATE')
        assert [len(r['errors']) for r in p['rows']] == [1, 0, 1]

    def test_dong_thieu_ma_sinh_vien(self, env):
        p = env.services.imports.validate(env.staff, xlsx_file(M01, [[1, '', 'Trần Thị B', '001099000099', '2024-2030', '']]), 'CREATE')
        assert 'Dòng 2' in p['rows'][0]['errors'][0] and 'Mã sinh viên' in p['rows'][0]['errors'][0]

    def test_tc12_bao_luu_khong_kem_quyet_dinh(self, env):
        create_accounts(env, 1)
        [a] = emails_of(env)
        raises_code('E-DECISION', env.services.imports.validate, env.staff, xlsx_file(M02, [[1, '', '', a]]), 'PRESERVE')
        raises_code('E-DECISION', env.services.imports.validate, env.staff, xlsx_file(M02, [[1, '', '', a]]), 'PRESERVE',
                    UploadedFile('QD.docx', b'x'), '1/QĐ', '2026-11-20')

    def test_email_sai_mien_khong_tim_thay_trung(self, env):
        create_accounts(env, 1)
        [a] = emails_of(env)
        rows = [[1, '', '', 'x@daihocyhanoi.edu.com'], [2, '', '', 'khong.co@daihocyhanoi.edu.vn'], [3, '', '', a], [4, '', '', a]]
        p = env.services.imports.validate(env.staff, xlsx_file(M02, rows), 'REVOKE')
        assert [(r['errorDetails'][0]['code'] if r['errorDetails'] else None) for r in p['rows']] == ['E-ROW', 'E-NOT-FOUND', None, 'E-DUP']

    def test_tc23_hieu_nang_5000_dong(self, env):
        rows = [[i + 1, f'2024{i + 1:05d}', 'Nguyễn Văn A', str(100000000000 + i), '2024-2030', ''] for i in range(5000)]
        f = xlsx_file(M01, rows)
        env.cfg.max_upload_bytes = f.size + 1
        t = time.monotonic()
        p = env.services.imports.validate(env.staff, f, 'CREATE')
        assert p['total'] == 5000
        assert time.monotonic() - t < 15  # NF-01

    def test_xem_truoc_phan_trang_va_loc_dong_loi(self, env):
        rows = [student(i + 1) for i in range(120)]
        rows[99] = student(100, cccd='123')
        p = env.services.imports.validate(env.staff, xlsx_file(M01, rows), 'CREATE')
        assert len(p['rows']) == 50
        assert len(env.services.imports.preview(p['batchId'], page=3)['rows']) == 20
        only = env.services.imports.preview(p['batchId'], only_errors=True)
        assert [r['row'] for r in only['rows']] == [101]

    def test_kiem_tra_tep_khong_doi_student_va_account(self, env):
        env.services.imports.validate(env.staff, xlsx_file(M01, [student(1)]), 'CREATE')
        assert env.repos.s['students'] == [] and env.repos.s['accounts'] == []


class TestXacNhanDanhSach:  # FR-03
    def test_tc09_xac_nhan_hop_le_tao_dung_mot_job(self):
        env = setup()
        p = env.services.imports.validate(env.staff, xlsx_file(M01, [student(1), student(2)]), 'CREATE')
        out = env.services.imports.confirm(p['batchId'], env.staff)
        assert out['status'] == 'QUEUED'
        assert env.repos.get_batch(p['batchId'])['status'] == 'CONFIRMED'
        assert len(env.repos.s['jobs']) == 1
        assert subset(env.repos.s['jobs'][0], {'jobType': 'CREATE_ACCOUNTS', 'total': 2, 'status': 'QUEUED'})

    def test_khong_xac_nhan_hai_lan_hoac_khi_con_loi(self):
        env = setup()
        ok = env.services.imports.validate(env.staff, xlsx_file(M01, [student(1)]), 'CREATE')
        env.services.imports.confirm(ok['batchId'], env.staff)
        raises_code('E-STATE', env.services.imports.confirm, ok['batchId'], env.staff)
        assert len(env.repos.s['jobs']) == 1
        bad = env.services.imports.validate(env.staff, xlsx_file(M01, [student(2, cccd='1')]), 'CREATE')
        raises_code('E-ROW', env.services.imports.confirm, bad['batchId'], env.staff)
        raises_code('E-NOT-FOUND', env.services.imports.confirm, 999, env.staff)


class TestTepXlsCu:  # DR-01, TC-03: tệp .xls cũ phải lưu lại thành .xlsx
    def test_tu_choi_tep_xls_kem_huong_dan(self):
        env = setup()
        e = raises_code('E-FILE-FORMAT', env.services.imports.validate, env.staff, UploadedFile('ds.xls', b'x'), 'CREATE')
        assert 'ds.xls' in e.detail and 'Save As' in e.detail
        assert env.repos.s['batches'] == []

    def test_tep_xls_doi_duoi_thanh_xlsx(self):
        env = setup()
        ole = bytes([0xD0, 0xCF, 0x11, 0xE0, 0xA1, 0xB1, 0x1A, 0xE1]) + bytes(512)
        e = raises_code('E-FILE-FORMAT', env.services.imports.validate, env.staff, UploadedFile('ds.xlsx', ole), 'CREATE')
        assert '.xls' in e.detail and 'Save As' in e.detail
