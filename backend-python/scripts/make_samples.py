"""Tạo bộ tệp dữ liệu giả để chạy thử bằng tay (xem HUONG-DAN-CHAY-THU.html). Dữ liệu hoàn toàn giả, không phải sinh viên thật.
Chạy: python -m scripts.make_samples

samples/M01_mau.xlsx            10 sinh viên hợp lệ (khởi tạo)
samples/thu-nghiem/M01_co_loi.xlsx     có lỗi E-ROW, E-DUP
samples/thu-nghiem/M01_sai_cot.xlsx    sai mẫu -> E-COLUMN
samples/thu-nghiem/M02_bao_luu.xlsx    2 email (bảo lưu)
samples/thu-nghiem/M02_thu_hoi.xlsx    3 email (thu hồi)
samples/thu-nghiem/M02_co_loi.xlsx     email sai miền, trùng, không tồn tại
samples/thu-nghiem/QD_mau.pdf          Quyết định giả để đính kèm
Email trong M02_* được tính sẵn theo quy tắc sinh địa chỉ, đúng khi khởi tạo M01_mau.xlsx trên CSDL trống.
"""
from pathlib import Path

from openpyxl import Workbook

from eam.logger import ensure_utf8_stdout
from eam.util.vn import generate_address

NAMES = ['Nguyễn Văn An', 'Trần Thị Bình', 'Lê Minh Châu', 'Phạm Quốc Dũng', 'Hoàng Thị Hà', 'Vũ Đức Huy', 'Đặng Thu Lan', 'Bùi Văn Nam', 'Ngô Thị Oanh', 'Đỗ Minh Phúc']
YEAR = '2024-2030'
M01_HEAD = ['STT', 'Mã sinh viên', 'Họ và tên', 'CCCD', 'Niên khóa', 'Số điện thoại']
PDF = (b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n'
       b'3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n')


def _save(path, title, head, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append(head)
    for r in rows:
        ws.append(r)
    wb.save(path)


def main():
    ensure_utf8_stdout()
    root = Path(__file__).resolve().parents[2] / 'samples'
    test = root / 'thu-nghiem'
    test.mkdir(parents=True, exist_ok=True)

    _save(root / 'M01_mau.xlsx', 'M.01', M01_HEAD,
          [[i + 1, f'2024{i + 1:04d}', n, f'0010990000{10 + i:02d}', YEAR, f'09000000{10 + i}'] for i, n in enumerate(NAMES)])

    taken = set()
    emails = []
    for n in NAMES:
        addr = generate_address(n, YEAR, taken.__contains__)
        taken.add(addr)
        emails.append(addr)

    _save(test / 'M01_co_loi.xlsx', 'M.01', M01_HEAD, [
        [1, '20250001', 'Phan Văn Khải', '001099000101', YEAR, '0900000101'],
        [2, '20250002', 'Mai Thị Liên', '123456', YEAR, ''],                 # CCCD không đủ 12 số -> E-ROW
        [3, '20250003', '', '001099000103', YEAR, ''],                      # thiếu họ tên -> E-ROW
        [4, '20250001', 'Phan Văn Khải', '001099000104', YEAR, ''],         # trùng mã SV với dòng đầu -> E-DUP
        [5, '20250005', 'Tạ Minh Quân', '001099000105', YEAR, 'abc'],       # SĐT sai -> E-ROW
    ])
    _save(test / 'M01_sai_cot.xlsx', 'M.01', ['STT', 'Tên', 'Lớp'], [[1, 'Nguyễn Văn A', 'K68']])
    _save(test / 'M02_bao_luu.xlsx', 'M.02', ['STT', 'Email'], [[1, emails[0]], [2, emails[1]]])
    _save(test / 'M02_thu_hoi.xlsx', 'M.02', ['STT', 'Email'], [[i + 1, e] for i, e in enumerate(emails[2:5])])
    _save(test / 'M02_co_loi.xlsx', 'M.02', ['STT', 'Email'], [
        [1, 'nguyenvana@gmail.com'],                    # sai miền -> E-ROW
        [2, emails[5]], [3, emails[5]],                 # trùng -> E-DUP
        [4, 'khongtontai99@daihocyhanoi.edu.vn'],       # không có tài khoản -> E-NOT-FOUND
    ])
    (test / 'QD_mau.pdf').write_bytes(PDF)
    print('Đã tạo samples/M01_mau.xlsx và samples/thu-nghiem/*')
    print('Email dự kiến:', ', '.join(emails))


if __name__ == '__main__':
    main()
