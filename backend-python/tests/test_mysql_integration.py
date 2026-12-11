"""
Kiểm thử tích hợp với MySQL 8 thật. Chỉ chạy khi đặt TEST_MYSQL=1 và đã migrate vào một CSDL thử MỚI
(hồ sơ chỉ đọc nên không xóa dữ liệu được; xóa CSDL rồi tạo lại để chạy lần nữa):
  DB_NAME=email_mgmt_test python -m scripts.migrate && TEST_MYSQL=1 DB_NAME=email_mgmt_test pytest -k mysql
"""
import os
from datetime import datetime

import pymysql
import pytest

from eam.util.dates import UTC, utcnow

pytestmark = pytest.mark.skipif(os.environ.get('TEST_MYSQL') != '1', reason='cần TEST_MYSQL=1 và MySQL thật')


@pytest.fixture(scope='module')
def ctx():
    from eam.config import load
    from eam.db import create_pool
    from eam.repositories.mysql_repos import MySqlRepos
    pool = create_pool(load().db)
    repos = MySqlRepos(pool)
    env = setup(repos=repos)
    yield pool, repos, env
    pool.close()


def _raw(pool, sql, params=()):
    with pool.connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def test_check_va_unique(ctx):
    _, repos, _ = ctx
    with pytest.raises(pymysql.MySQLError):
        repos.insert_student({'studentId': 'X1', 'cccd': '123', 'fullName': 'A', 'academicYear': '2024'})
    repos.insert_student({'studentId': 'X1', 'cccd': '001099999999', 'fullName': 'A', 'academicYear': '2024'})
    with pytest.raises(pymysql.MySQLError):
        repos.insert_student({'studentId': 'X2', 'cccd': '001099999999', 'fullName': 'B', 'academicYear': '2024'})
    with pytest.raises(pymysql.MySQLError):
        repos.insert_account({'studentId': 'X1', 'emailAddress': 'a@gmail.com', 'status': 'ACTIVE', 'activatedAt': utcnow()})


def test_cot_sinh_tu_dong(ctx):
    _, repos, _ = ctx
    eid = repos.insert_account({'studentId': 'X1', 'emailAddress': 'x.a24@daihocyhanoi.edu.vn', 'status': 'ACTIVE', 'activatedAt': utcnow()})
    repos.update_account(eid, {'status': 'PENDING_DELETION', 'noticeSentAt': datetime(2026, 12, 1, 9, tzinfo=UTC)})
    assert repos.get_account(eid)['scheduledDeletionDate'] == '2026-12-31'


def test_tc20_trigger_chan_update_delete(ctx):
    pool, repos, env = ctx
    batch_id = repos.insert_batch({'processType': 'CREATE', 'status': 'COMPLETED', 'sourceFilePath': '/x', 'uploadedBy': env.staff_id, 'uploadedAt': utcnow()})
    rid = repos.insert_record({'batchId': batch_id, 'archivedAt': datetime(2026, 12, 1, tzinfo=UTC)})
    assert repos.get_record(rid)['retentionUntil'] == '2031-12-01'
    with pytest.raises(Exception, match='chi doc'):
        _raw(pool, 'UPDATE work_record SET archived_at = NOW() WHERE record_id = %s', [rid])
    with pytest.raises(Exception, match='chi doc'):
        _raw(pool, 'DELETE FROM work_record WHERE record_id = %s', [rid])


def test_giao_dich_rollback(ctx):
    pool, repos, _ = ctx

    def boom(tx):
        tx.insert_decision({'decisionNo': 'T', 'issuedDate': '2026-01-01', 'pdfPath': '/p'})
        raise RuntimeError('boom')

    with pytest.raises(RuntimeError, match='boom'):
        repos.transaction(boom)
    assert _raw(pool, "SELECT COUNT(*) n FROM decision WHERE decision_no = 'T'")[0]['n'] == 0


def test_luong_day_du(ctx):
    _, repos, env = ctx
    create_accounts(env, 3)
    emails = [e for e in emails_of(env) if not e.startswith('x.a24')]
    assert len(emails) == 3
    b = start_revocation(env, emails)
    env.services.revocations.request_notices(b, env.staff)
    env.services.worker.drain()
    # >= 3: run_daily xóa MỌI tài khoản đến hạn, kể cả x.a24 do test_cot_sinh_tu_dong tạo (cùng CSDL)
    assert env.services.deletion.run_daily('2026-12-31')['succeeded'] >= 3
    assert repos.get_batch(b)['status'] == 'COMPLETED'
    assert all(repos.find_account_by_address(e)['status'] == 'DELETED' for e in emails)
