"""Các phần báo cáo mô tả: màn hình Tổng quan (E-DELETE), nhật ký truy cập trái phép (QS-05), metrics và mã tương quan."""
from datetime import datetime

from eam import correlation
from eam.util.dates import UTC
from tests.helpers import API, M01, create_accounts, login_client, setup, start_revocation, student, xlsx_file


class TestTongQuan:
    def test_thong_ke_tai_khoan_theo_trang_thai(self):
        env = setup()
        create_accounts(env, 3)
        r = login_client(env.app).get(f'{API}/dashboard')
        assert r.status_code == 200
        assert r.json['accountsByStatus'] == {'ACTIVE': 3, 'PRESERVED': 0, 'PENDING_DELETION': 0, 'DELETED': 0}
        assert r.json['deleteWarning'] is None and r.json['activeJobs'] == []
        assert r.json['recentBatches'][0]['processType'] == 'CREATE'

    def test_canh_bao_e_delete_khi_xoa_loi(self):
        env = setup()
        create_accounts(env, 2)
        emails = sorted(a['emailAddress'] for a in env.repos.search_accounts({}))
        batch_id = start_revocation(env, emails)
        env.services.revocations.request_notices(batch_id, env.staff)
        env.services.worker.drain()
        env.gateway.fail_for.add(emails[0])
        env.services.deletion.run_daily('2026-12-31')
        env.clock.now = datetime(2027, 1, 2, 9, 0, tzinfo=UTC)
        out = login_client(env.app).get(f'{API}/dashboard').json
        assert out['deleteWarning']['code'] == 'E-DELETE' and out['deleteWarning']['count'] == 1
        assert out['overdue'][0]['emailAddress'] == emails[0]
        assert out['accountsByStatus']['DELETED'] == 1 and out['accountsByStatus']['PENDING_DELETION'] == 1

    def test_tac_vu_dang_cho_hien_trong_tong_quan(self):
        env = setup()
        client = login_client(env.app)
        env.repos.insert_job({'jobType': 'DELETE_ACCOUNTS', 'total': 4})
        jobs = client.get(f'{API}/dashboard').json['activeJobs']
        assert len(jobs) == 1 and jobs[0]['status'] == 'QUEUED'


class TestNhatKyTruyCapTraiPhep:  # QS-05
    def test_yeu_cau_chua_dang_nhap_duoc_ghi_audit(self):
        env = setup()
        c = env.app.test_client()
        assert c.get(f'{API}/accounts').status_code == 401
        assert c.get(f'{API}/auth/me').status_code == 401  # giao diện gọi khi mở trang: không ghi nhật ký
        denied = [a for a in env.repos.s['audit'] if a['action'] == 'ACCESS_DENIED']
        assert len(denied) == 1 and denied[0]['target'] == 'GET /api/v1/accounts'

    def test_can_bo_bi_khoa_duoc_ghi_audit_kem_ma_can_bo(self):
        env = setup()
        agent = login_client(env.app)
        env.repos.s['staff'][0]['isActive'] = False
        assert agent.get(f'{API}/accounts').status_code == 403
        denied = [a for a in env.repos.s['audit'] if a['action'] == 'ACCESS_DENIED']
        assert denied and denied[0]['staffId'] == env.staff_id


class TestMetricsVaMaTuongQuan:
    def test_metrics_dang_prometheus(self):
        env = setup()
        create_accounts(env, 2)
        assert env.app.test_client().get(f'{API}/metrics').status_code == 401
        text = login_client(env.app).get(f'{API}/metrics').get_data(as_text=True)
        assert 'import_validate_seconds_count' in text
        assert 'jobs_total{type="CREATE_ACCOUNTS",status="DONE"} 1' in text
        assert 'account_deletions_total 0' in text
        assert 'notices_total' in text

    def test_phan_hoi_co_ma_tuong_quan(self):
        env = setup()
        c = env.app.test_client()
        assert len(c.get(f'{API}/health').headers['X-Request-Id']) == 16
        assert c.get(f'{API}/health', headers={'X-Request-Id': 'abc-123'}).headers['X-Request-Id'] == 'abc-123'
        assert c.get(f'{API}/health', headers={'X-Request-Id': 'x y;<>'}).headers['X-Request-Id'] != 'x y;<>'

    def test_ma_tuong_quan_di_tu_yeu_cau_vao_job(self):
        env = setup()
        create_accounts(env, 1)
        batch = env.services.imports.validate(env.staff, xlsx_file(M01, [student(7)]), 'CREATE')
        token = correlation.set_id('req-abc')
        try:
            out = env.services.imports.confirm(batch['batchId'], env.staff)
        finally:
            correlation.reset(token)
        assert env.repos.get_job(out['jobId'])['correlationId'] == 'req-abc'
