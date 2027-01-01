"""Ca kiểm thử hồi quy sau đợt rà soát cuối: Quyết định đính kèm, chạy tiếp tác vụ xóa, thứ tự tra cứu tài khoản."""
import pytest

from eam.middleware.upload import UploadedFile
from tests.helpers import M02, create_accounts, pdf, raises_code, setup, xlsx_file


@pytest.fixture
def env():
    return setup()


def _addresses(env, n):
    create_accounts(env, n)
    return [a['emailAddress'] for a in env.repos.search_accounts({})]


def test_quyet_dinh_khong_hop_le_khi_thu_hoi_khong_bao_nham_la_bao_luu(env):
    address = _addresses(env, 1)[0]
    file = xlsx_file(M02, [[1, '', '', address]])
    e = raises_code('E-DECISION', env.services.imports.validate, env.staff, file, 'REVOKE', pdf(), '', '2026-12-01')
    assert 'Bảo lưu' not in e.detail and 'số và ngày ký' in e.detail


def test_quyet_dinh_vuot_dung_luong_bi_tu_choi(env):
    address = _addresses(env, 1)[0]
    file = xlsx_file(M02, [[1, '', '', address]])
    limit = env.cfg.max_upload_bytes
    fit, over = (UploadedFile('QD.pdf', b'%PDF'.ljust(n, b' ')) for n in (limit, limit + 1))
    e = raises_code('E-FILE-SIZE', env.services.imports.validate, env.staff, file, 'PRESERVE', over, '12/QĐ', '2026-12-01')
    assert 'Quyết định' in e.detail
    assert env.services.imports.validate(env.staff, file, 'PRESERVE', fit, '12/QĐ', '2026-12-01')['errorCount'] == 0


def test_tac_vu_xoa_chay_tiep_tra_ve_tong_gom_phan_da_xoa(env):
    job_id = env.repos.insert_job({'jobType': 'DELETE_ACCOUNTS', 'total': 5, 'status': 'RUNNING'})
    env.repos.update_job(job_id, {'succeeded': 5})
    out = env.services.deletion.run_daily('2026-12-31', env.repos.get_job(job_id))
    assert out['total'] == out['succeeded'] + out['failed'] == 5


def test_tra_cuu_tai_khoan_moi_nhat_len_dau(env):
    _addresses(env, 3)
    ids = [a['emailId'] for a in env.repos.search_accounts({})]
    assert ids == sorted(ids, reverse=True) and len(ids) == 3
