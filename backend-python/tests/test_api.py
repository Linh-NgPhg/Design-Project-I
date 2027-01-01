import json
from urllib.parse import unquote

import bcrypt
import pytest

from eam.config import load
from eam.errors import AppError
from eam.integration.adapter_factory import create_gateway
from eam.integration.email_system_adapter import EmailSystemAdapter
from eam.integration.email_system_gateway import AddressTaken, assert_gateway
from eam.integration.mock_email_system_adapter import MockEmailSystemAdapter
from tests.helpers import API, M01, M02, create_accounts, emails_of, login_client, make_xlsx, setup, student, subset, upload


class TestXacThucVaPhanQuyen:  # FR-01, SR-F01, QS-05
    def test_tc01_dang_nhap_sai_thong_bao_chung(self):
        env = setup()
        c = env.app.test_client()
        bad = c.post(f'{API}/auth/login', json={'email': 'canbo@daihocyhanoi.edu.vn', 'password': 'sai'})
        unknown = c.post(f'{API}/auth/login', json={'email': 'khong.co@x.vn', 'password': 'sai'})
        assert bad.status_code == 401 and unknown.status_code == 401
        assert bad.json['error']['code'] == 'E-AUTH'
        assert bad.json['error']['message'] == unknown.json['error']['message']
        assert c.post(f'{API}/auth/login', json={}).status_code == 401
        login_client(env.app)
        assert [a['action'] for a in env.repos.s['audit']] == ['LOGIN_FAILED'] * 3 + ['LOGIN_SUCCESS']  # kể cả lần bỏ trống (QS-05)

    def test_tc17_chua_dang_nhap_401(self):
        env = setup()
        c = env.app.test_client()
        for method, url in [('get', '/accounts'), ('get', '/work-records'), ('get', '/revocations'), ('post', '/imports'), ('get', '/jobs/1'), ('get', '/auth/me')]:
            r = getattr(c, method)(API + url)
            assert r.status_code == 401
            assert r.json['error']['code'] == 'E-SESSION'
            assert 'rows' not in r.json
        agent = login_client(env.app)
        assert agent.get(f'{API}/auth/me').status_code == 200
        assert agent.post(f'{API}/auth/logout').status_code == 204
        assert agent.get(f'{API}/accounts').status_code == 401

    def test_can_bo_bi_khoa_quyen_403(self):
        env = setup()
        agent = login_client(env.app)
        env.repos.s['staff'][0]['isActive'] = False
        r = agent.get(f'{API}/accounts')
        assert r.status_code == 403 and r.json['error']['code'] == 'E-FORBIDDEN'

    def test_tc17_mat_khau_duoc_bam(self):
        env = setup()
        h = env.repos.s['staff'][0]['passwordHash']
        assert 'Passw0rd!' not in h
        assert bcrypt.checkpw(b'Passw0rd!', h.encode())

    def test_json_hong_bi_tu_choi(self):
        env = setup()
        r = env.app.test_client().post(f'{API}/auth/login', data='{khong-phai-json', content_type='application/json')
        assert r.status_code == 422 and r.json['error']['code'] == 'E-ROW'


class TestLuong3BuocQuaRest:
    def test_tai_len_xem_truoc_xac_nhan_job_ho_so(self):
        env = setup()
        agent = login_client(env.app)
        up = upload(agent, 'CREATE', (make_xlsx(M01, [student(1), student(2), student(3, cccd='1')]), 'ds.xlsx'))
        assert up.status_code == 201
        assert subset(up.json, {'status': 'VALIDATED', 'total': 3, 'valid': 2, 'errorCount': 1})
        assert 'CCCD' in up.json['rows'][2]['errors'][0]
        assert agent.post(f"{API}/imports/{up.json['batchId']}/confirm").status_code == 422
        ok = upload(agent, 'CREATE', (make_xlsx(M01, [student(1), student(2)]), 'ds.xlsx'))
        assert ok.status_code == 201
        pv = agent.get(f"{API}/imports/{ok.json['batchId']}?onlyErrors=true")
        assert pv.status_code == 200 and pv.json['rows'] == []
        cf = agent.post(f"{API}/imports/{ok.json['batchId']}/confirm")
        assert cf.status_code == 202
        assert agent.post(f"{API}/imports/{ok.json['batchId']}/confirm").status_code == 409
        env.services.worker.drain()
        job = agent.get(f"{API}/jobs/{cf.json['jobId']}")
        assert job.status_code == 200 and subset(job.json, {'status': 'DONE', 'total': 2, 'succeeded': 2, 'failed': 0})
        recs = agent.get(f'{API}/work-records?type=CREATE')
        assert recs.status_code == 200 and len(recs.json) == 1
        ex = agent.get(f"{API}/work-records/{recs.json[0]['recordId']}/export")
        assert ex.status_code == 200 and 'spreadsheetml' in ex.headers['Content-Type']
        assert len(agent.get(f'{API}/accounts?status=ACTIVE').json) == 2
        assert agent.get(f'{API}/imports/9999').status_code == 404
        assert agent.get(f'{API}/jobs/abc').status_code == 404

    def test_loi_tep(self):
        env = setup(max_upload_bytes=20000)
        agent = login_client(env.app)
        r = upload(agent, 'CREATE', (b'a,b', 'ds.csv'))
        assert r.status_code == 400 and r.json['error']['code'] == 'E-FILE-FORMAT'
        r = upload(agent, 'CREATE', (bytes(30000), 'big.xlsx'))
        assert r.status_code == 413 and r.json['error']['code'] == 'E-FILE-SIZE'
        r = upload(agent, 'CREATE', (make_xlsx(['STT', 'Họ và tên'], [[1, 'a']]), 'x.xlsx'))
        assert r.status_code == 422 and r.json['error']['code'] == 'E-COLUMN'
        create_accounts(env, 1)
        [a] = emails_of(env)
        m02 = make_xlsx(M02, [[1, '', '', a]])
        r = upload(agent, 'PRESERVE', (m02, 'x.xlsx'))
        assert r.status_code == 400 and r.json['error']['code'] == 'E-DECISION'
        r = upload(agent, 'PRESERVE', (m02, 'x.xlsx'), (b'%PDF-1.4 x', 'qd.pdf'), decisionNo='1/QĐ', decisionDate='2026-11-20')
        assert r.status_code == 201

    def test_thu_hoi_qua_rest(self):
        env = setup()
        agent = login_client(env.app)
        create_accounts(env, 2)
        emails = emails_of(env)
        up = upload(agent, 'REVOKE', (make_xlsx(M02, [[i + 1, '', '', e] for i, e in enumerate(emails)]), 'x.xlsx'))
        assert up.status_code == 201
        b = up.json['batchId']
        cf = agent.post(f'{API}/imports/{b}/confirm')
        assert cf.status_code == 200 and cf.json['status'] == 'NOTICE_PENDING'
        s = agent.post(f'{API}/revocations/{b}/notifications')
        assert s.status_code == 202 and subset(s.json, {'status': 'QUEUED', 'total': 2})
        assert agent.post(f'{API}/revocations/{b}/notifications').status_code == 409
        env.services.worker.drain()
        d = agent.get(f'{API}/revocations/{b}')
        assert d.status_code == 200
        assert all(i['noticeStatus'] == 'SENT' and i['scheduledDeletionDate'] == '2026-12-31' for i in d.json['items'])
        assert len(agent.get(f'{API}/revocations?status=NOTICE_SENT').json) == 1
        assert agent.post(f'{API}/revocations/{b}/notifications/retry').status_code == 404
        assert agent.get(f'{API}/revocations/9999').status_code == 404
        t = agent.get(f'{API}/templates/CREATE')
        assert t.status_code == 200 and 'spreadsheetml' in t.headers['Content-Type']

    def test_thoi_diem_tra_ve_dang_iso(self):
        env = setup()
        agent = login_client(env.app)
        create_accounts(env, 1)
        acc = agent.get(f'{API}/accounts').json[0]
        assert acc['activatedAt'] == '2026-12-01T09:00:00.000Z'


def fake_school():
    accounts = {}

    def fetch_impl(url, method, headers, body):
        email = unquote(url.split('/accounts/')[1].split('/')[0])
        if '/preserve' in url:
            return 200 if email in accounts else 404
        if method == 'PUT':
            return 201 if accounts.setdefault(email, json.loads(body)['studentId']) == json.loads(body)['studentId'] else 409
        if method == 'DELETE':
            had = email in accounts
            accounts.pop(email, None)
            return 204 if had else 404
        return 200 if email in accounts else 404

    return EmailSystemAdapter('https://mail.example/api', 't', fetch_impl)


class TestHopDongGateway:  # QS-07
    # Cùng một bộ kiểm thử hợp đồng chạy cho cả bản giả lập và adapter thật (dùng fetch giả).
    @pytest.mark.parametrize('make', [MockEmailSystemAdapter, fake_school], ids=['MockEmailSystemAdapter', 'EmailSystemAdapter'])
    def test_tao_kiem_tra_bao_luu_xoa_lu_dang(self, make):
        g = assert_gateway(make())
        e = 'a.nv24@daihocyhanoi.edu.vn'
        g.create_account(e, 'A', '1')
        g.create_account(e, 'A', '1')
        with pytest.raises(AddressTaken):
            g.create_account(e, 'B', '2')  # địa chỉ của người khác: không được nhận nhầm là đã tạo xong
        assert g.exists(e) is True
        g.preserve_account(e)
        g.delete_account(e)
        g.delete_account(e)
        assert g.exists(e) is False

    def test_adapter_that_bao_e_email_system(self):
        def refused(*a):
            raise ConnectionRefusedError('ECONNREFUSED')
        down = EmailSystemAdapter('https://x', 't', refused)
        with pytest.raises(AppError) as ei:
            down.create_account('a@b', 'A', '1')
        assert ei.value.code == 'E-EMAIL-SYSTEM'
        err5 = EmailSystemAdapter('https://x', 't', lambda *a: 500)
        with pytest.raises(AppError) as ei:
            err5.delete_account('a@b')
        assert ei.value.code == 'E-EMAIL-SYSTEM'

    def test_doi_email_mode_khong_doi_service(self):  # QS-07
        assert isinstance(create_gateway(load({'EMAIL_MODE': 'mock'})), MockEmailSystemAdapter)
        assert isinstance(create_gateway(load({'EMAIL_MODE': 'school', 'SCHOOL_API_URL': 'https://x', 'SCHOOL_API_TOKEN': 't'})), EmailSystemAdapter)
        with pytest.raises(ValueError, match='SCHOOL_API_URL'):
            create_gateway(load({'EMAIL_MODE': 'school'}))
