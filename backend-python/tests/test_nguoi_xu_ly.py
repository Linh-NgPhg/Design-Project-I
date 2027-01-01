"""Người xử lý trong hồ sơ công việc."""
import io

from openpyxl import load_workbook

from tests.helpers import API, M02, create_accounts, emails_of, login_client, pdf, setup, subset, xlsx_file


def test_ho_so_hien_nguoi_tai_va_nguoi_xac_nhan():
    """Hồ sơ hiện đúng tên khi người tải lên và người xác nhận khác nhau."""
    env = setup()
    staff_id = env.repos.create_staff({'email': 'moi@daihocyhanoi.edu.vn', 'passwordHash': 'x', 'fullName': 'Trần Thị Mới'})
    c = login_client(env.app)
    create_accounts(env, 1)
    p = env.services.imports.validate(env.staff, xlsx_file(M02, [[1, '', '', emails_of(env)[0]]]), 'PRESERVE', pdf(), '1/QĐ', '2026-11-20')
    env.services.imports.confirm(p['batchId'], {'staffId': staff_id})
    env.services.worker.drain()
    rec = c.get(f'{API}/work-records?type=PRESERVE').json[0]
    assert subset(rec, {'uploadedByName': 'Cán bộ Thử', 'confirmedByName': 'Trần Thị Mới'})
    assert c.get(f'{API}/work-records/{rec["recordId"]}').json['confirmedAt'].startswith('2026-12-01')
    ws = load_workbook(io.BytesIO(c.get(f'{API}/work-records/{rec["recordId"]}/export').data)).active
    assert [x[-1].value for x in ws.iter_rows()] == ['Người xử lý', 'Trần Thị Mới']
