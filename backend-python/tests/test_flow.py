import io
from datetime import datetime

import pytest
from openpyxl import load_workbook

from eam.util.dates import UTC
from tests.helpers import M02, create_accounts, emails_of, pdf, raises_code, setup, start_revocation, student, subset, xlsx_file


class TestTaoTaiKhoanHangLoat:  # FR-03
    def test_tao_du_tai_khoan_active_email_duy_nhat(self):
        env = setup()
        batch_id = create_accounts(env, 5)
        accs = env.repos.search_accounts({})
        assert len(accs) == 5
        assert len({a['emailAddress'] for a in accs}) == 5
        assert all(a['status'] == 'ACTIVE' and a['emailAddress'].endswith('@daihocyhanoi.edu.vn') for a in accs)
        assert sorted(env.gateway.accounts) == emails_of(env)
        assert env.repos.get_batch(batch_id)['status'] == 'COMPLETED'
        rec = env.repos.find_record_by_batch(batch_id)
        assert len(env.repos.list_details(rec['recordId'])) == 5
        assert subset(env.services.jobs.get(1), {'status': 'DONE', 'total': 5, 'succeeded': 5, 'failed': 0})

    def test_tc10_mot_dong_loi_khong_lam_hong_ca_danh_sach(self):  # QS-04
        env = setup()
        rows = [[i, f'2024000{i}', f'Nguyễn Văn Sv{"ABC"[i - 1]}', f'00109900000{i}', '2024-2030', ''] for i in (1, 2, 3)]
        env.gateway.fail_for.add('svb.nv24@daihocyhanoi.edu.vn')  # địa chỉ của sinh viên thứ 2
        batch_id = create_accounts(env, 0, rows)
        job = env.services.jobs.get(1)
        assert subset(job, {'status': 'DONE', 'total': 3, 'succeeded': 2, 'failed': 1})
        assert len(job['errors']) == 1 and 'E-EMAIL-SYSTEM' in job['errors'][0]['message']
        assert [x['result'] for x in env.repos.all_rows(batch_id)] == ['SUCCESS', 'FAILED', 'SUCCESS']
        assert len(env.repos.search_accounts({})) == 2

    def test_chay_lai_job_khong_tao_trung(self):  # lũy đẳng
        env = setup()
        batch_id = create_accounts(env, 3)
        env.repos.update_batch(batch_id, {'status': 'CONFIRMED'})
        job_id = env.repos.insert_job({'batchId': batch_id, 'jobType': 'CREATE_ACCOUNTS', 'total': 3})
        env.services.jobs.run(env.repos.get_job(job_id))
        assert len(env.repos.search_accounts({})) == 3


class TestBaoLuu:  # FR-04
    def test_tc13_active_sang_preserved_dong_sai_trang_thai_failed(self):
        env = setup()
        create_accounts(env, 2)
        a, b = emails_of(env)
        p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', a], [2, '', '', b]]), 'PRESERVE', pdf(), '123/QĐ-ĐHYHN', '2026-11-20')
        assert p['errorCount'] == 0
        # tài khoản b bị thu hồi xen vào giữa lúc xác nhận và chạy job -> FAILED dòng đó
        env.services.imports.confirm(p['batchId'], env.staff)
        acc = env.repos.find_account_by_address(b)
        env.repos.update_account(acc['emailId'], {'status': 'PENDING_DELETION'})
        env.services.worker.drain()
        assert env.repos.find_account_by_address(a)['status'] == 'PRESERVED'
        assert env.repos.find_account_by_address(b)['status'] == 'PENDING_DELETION'
        job = env.services.jobs.get(2)
        assert subset(job, {'succeeded': 1, 'failed': 1, 'status': 'DONE'})
        assert 'E-STATE' in job['errors'][0]['message']
        assert env.gateway.accounts[a]['state'] == 'PRESERVED'

    def test_bao_luu_chi_nhan_tai_khoan_active(self):
        env = setup()
        create_accounts(env, 1)
        [a] = emails_of(env)
        acc = env.repos.find_account_by_address(a)
        env.repos.update_account(acc['emailId'], {'status': 'PENDING_DELETION'})
        p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', a]]), 'PRESERVE', pdf(), '1/QĐ', '2026-11-20')
        assert p['rows'][0]['errorDetails'][0]['code'] == 'E-STATE'


class TestThuHoi:  # FR-05, FR-06, SR-F04
    @pytest.fixture
    def prepared(self):
        env = setup()
        create_accounts(env, 3)
        emails = emails_of(env)
        return env, emails, start_revocation(env, emails)

    def test_xac_nhan_thu_hoi_chua_gui_thu(self, prepared):
        env, _, batch_id = prepared
        assert env.repos.get_batch(batch_id)['status'] == 'NOTICE_PENDING'
        assert env.mailer.sent == []

    def test_tc15_tc17_gui_pl01_thanh_cong(self, prepared):
        env, emails, batch_id = prepared
        job_id = env.services.revocations.request_notices(batch_id, env.staff)['jobId']
        assert env.mailer.sent == []  # trả jobId ngay, chưa gửi
        env.services.worker.drain()
        assert sorted(m['to'] for m in env.mailer.sent) == emails
        assert '31/12/2026' in env.mailer.sent[0]['text']
        for e in emails:
            a = env.repos.find_account_by_address(e)
            assert a['status'] == 'PENDING_DELETION' and a['scheduledDeletionDate'] == '2026-12-31'
        assert subset(env.services.jobs.get(job_id), {'status': 'DONE', 'total': 3, 'succeeded': 3, 'failed': 0, 'warning': None})
        assert env.repos.get_batch(batch_id)['status'] == 'NOTICE_SENT'

    def test_e_already_sent(self, prepared):
        env, _, batch_id = prepared
        env.services.revocations.request_notices(batch_id, env.staff)
        raises_code('E-ALREADY-SENT', env.services.revocations.request_notices, batch_id, env.staff)
        env.services.worker.drain()
        raises_code('E-ALREADY-SENT', env.services.revocations.request_notices, batch_id, env.staff)
        raises_code('E-NOT-FOUND', env.services.revocations.request_notices, 12345, env.staff)

    def test_tc16_thu_loi_va_gui_lai(self, prepared):
        env, emails, batch_id = prepared
        env.mailer.fail_for.add(emails[1])
        job_id = env.services.revocations.request_notices(batch_id, env.staff)['jobId']
        env.services.worker.drain()
        bad = env.repos.find_account_by_address(emails[1])
        assert bad['status'] == 'ACTIVE' and bad['scheduledDeletionDate'] is None
        job = env.services.jobs.get(job_id)
        assert subset(job, {'succeeded': 2, 'failed': 1}) and job['warning']['code'] == 'E-SEND-PARTIAL'
        assert env.repos.list_notifications(batch_id, status='FAILED')[0]['attempts'] == 1
        # gửi lại
        env.mailer.fail_for.clear()
        before = len(env.mailer.sent)
        retry = env.services.revocations.retry_failed(batch_id, env.staff)
        env.services.worker.drain()
        assert len(env.mailer.sent) - before == 1  # thư đã SENT không gửi lần hai
        assert env.mailer.sent[-1]['to'] == emails[1]
        assert env.repos.find_account_by_address(emails[1])['status'] == 'PENDING_DELETION'
        assert subset(env.services.jobs.get(retry['jobId']), {'total': 1, 'succeeded': 1, 'failed': 0})
        raises_code('E-NOT-FOUND', env.services.revocations.retry_failed, batch_id, env.staff)
        n = next(x for x in env.repos.list_notifications(batch_id, status='SENT') if x['emailId'] == bad['emailId'])
        assert n['attempts'] == 2

    def test_tc18_tc19_bo_lap_lich_xoa(self, prepared):
        env, emails, batch_id = prepared
        env.services.revocations.request_notices(batch_id, env.staff)
        env.services.worker.drain()
        assert env.services.deletion.run_daily('2026-12-30')['total'] == 0  # ngày thứ 29: chưa xóa
        env.gateway.fail_for.add(emails[0])  # lỗi hệ thống email với một tài khoản
        assert subset(env.services.deletion.run_daily('2026-12-31'), {'total': 3, 'succeeded': 2, 'failed': 1})
        assert env.repos.find_account_by_address(emails[0])['status'] == 'PENDING_DELETION'
        assert env.repos.get_batch(batch_id)['status'] == 'NOTICE_SENT'
        env.gateway.fail_for.clear()
        assert subset(env.services.deletion.run_daily('2027-01-02'), {'total': 1, 'succeeded': 1})  # chạy bù sau khi bỏ lỡ
        assert env.services.deletion.run_daily('2027-01-03')['total'] == 0  # lũy đẳng
        for e in emails:
            a = env.repos.find_account_by_address(e)
            assert a['status'] == 'DELETED' and a['deletedAt']
        assert len(env.gateway.accounts) == 0
        assert env.repos.get_batch(batch_id)['status'] == 'COMPLETED'


class TestHoSoCongViec:  # FR-07, FR-08, DR-03, DR-04
    def test_tc20_ho_so_chi_doc(self):
        env = setup()
        create_accounts(env, 1)
        with pytest.raises(Exception, match='chi doc'):
            env.repos.update_record(1, {})
        with pytest.raises(Exception, match='chi doc'):
            env.repos.delete_record(1)

    def test_tc21_moi_dot_dung_mot_ho_so(self):
        env = setup()
        b = create_accounts(env, 2)
        assert len(env.repos.s['records']) == 1
        rec = env.services.work_records.get(env.repos.find_record_by_batch(b)['recordId'])
        assert len(rec['details']) == 2 and rec['retentionUntil'] == '2031-12-01'
        with pytest.raises(ValueError, match='UNIQUE'):
            env.repos.insert_record({'batchId': b, 'archivedAt': datetime.now(UTC)})

    def test_tc22_xuat_excel_het_han_va_khong_doi(self):
        env = setup()
        b = create_accounts(env, 2)
        rid = env.repos.find_record_by_batch(b)['recordId']
        before = env.repos.list_details(rid)
        ws = load_workbook(io.BytesIO(env.services.work_records.export(rid))).worksheets[0]
        assert ws.cell(1, 2).value == 'Mã sinh viên'
        assert ws.max_row == 3
        assert env.repos.list_details(rid) == before
        env.clock.now = datetime(2031, 12, 2, tzinfo=UTC)
        raises_code('E-EXPIRED', env.services.work_records.export, rid)
        assert len(env.services.work_records.list({'type': 'CREATE'})) == 1
        assert len(env.services.work_records.list({'type': 'REVOKE'})) == 0

    def test_ho_so_bao_luu_co_quyet_dinh(self):
        env = setup()
        create_accounts(env, 1)
        [a] = emails_of(env)
        p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', a]]), 'PRESERVE', pdf(), '123/QĐ-ĐHYHN', '2026-11-20')
        env.services.imports.confirm(p['batchId'], env.staff)
        env.services.worker.drain()
        rid = env.repos.find_record_by_batch(p['batchId'])['recordId']
        assert env.services.work_records.get(rid)['decision']['decisionNo'] == '123/QĐ-ĐHYHN'
        assert env.services.work_records.decision_file(rid)['buffer'].startswith(b'%PDF')

    def test_tra_cuu_tai_khoan_va_lich_su(self):
        env = setup()
        create_accounts(env, 2)
        assert len(env.services.accounts.search({'q': 'svb'})) == 1
        acc = env.services.accounts.search({'status': 'ACTIVE'})[0]
        assert env.services.accounts.detail(acc['emailId'])['history'][0]['action'] == 'CREATED'
        raises_code('E-NOT-FOUND', env.services.accounts.detail, 999)


def test_student_helper_khop_ban_js():
    assert student(1) == [1, '20240001', 'Nguyễn Văn SvB', '001099000001', '2024-2030', '0900000000']
