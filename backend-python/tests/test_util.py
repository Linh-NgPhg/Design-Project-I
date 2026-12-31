from datetime import datetime

from eam.util.dates import UTC, compute_deletion_date, compute_retention_until, ymd
from eam.util.vn import base_local_part, generate_address


class TestSinhDiaChiEmail:  # TC-11
    def test_theo_quy_uoc_ten_chu_cai_dau_ho_dem_nam(self):
        assert base_local_part('Nguyễn Văn A', '2024-2030') == 'a.nv24'
        assert base_local_part('Trần Thị B', '2024-2030') == 'b.tt24'
        assert base_local_part('Đặng Thu Lan', '2023-2029') == 'lan.dt23'

    def test_hai_sinh_vien_cung_ho_ten_cho_dia_chi_khac_nhau(self):
        taken = set()
        a = generate_address('Nguyễn Văn A', '2024-2030', lambda x: x in taken)
        taken.add(a)
        b = generate_address('Nguyễn Văn A', '2024-2030', lambda x: x in taken)
        assert a == 'a.nv24@daihocyhanoi.edu.vn'
        assert b == 'a.nv242@daihocyhanoi.edu.vn'

    def test_ten_rong_khong_sinh_duoc_dia_chi(self):
        assert generate_address('', '2024', lambda x: False) is None


class TestQuyTacNgay:  # TC-17, DR-04
    sent = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def test_ngay_xoa_bang_ngay_gui_cong_30(self):
        assert compute_deletion_date(self.sent) == '2026-12-31'

    def test_bien_29_30_31_ngay(self):
        due = compute_deletion_date(self.sent)
        assert not ('2026-12-30' >= due)  # ngày thứ 29: chưa đến hạn
        assert '2026-12-31' >= due  # ngày thứ 30: đến hạn
        assert '2027-01-01' >= due

    def test_tc11_tinh_theo_ngay_viet_nam(self):
        # 06:30 ngày 01/12 giờ Việt Nam vẫn là 30/11 theo UTC
        assert compute_deletion_date(datetime(2026, 11, 30, 23, 30, tzinfo=UTC)) == '2026-12-31'
        assert ymd(datetime(2026, 11, 30, 16, 59, tzinfo=UTC)) == '2026-11-30'
        assert ymd(datetime(2026, 11, 30, 17, 0, tzinfo=UTC)) == '2026-12-01'
        assert compute_retention_until(datetime(2026, 11, 30, 23, 30, tzinfo=UTC)) == '2031-12-01'

    def test_han_luu_5_nam(self):
        assert compute_retention_until(self.sent) == '2031-12-01'
        assert compute_retention_until(datetime(2028, 2, 29, tzinfo=UTC)) == '2033-03-01'
