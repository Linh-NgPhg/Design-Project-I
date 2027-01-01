"""Đọc danh sách Excel .xlsx (openpyxl) theo mẫu M.01, M.02; tạo tệp Excel xuất hồ sơ và tệp mẫu (openpyxl)."""
import re
from datetime import date, datetime
from io import BytesIO
from itertools import chain, islice

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from ..errors import AppError
from .vn import strip_accents


def _norm(s):
    return re.sub(r'[^a-z0-9]', '', strip_accents(s))


# Cột theo mẫu M.01 (khởi tạo) và M.02 (bảo lưu, thu hồi).
ALIASES = {
    'studentId': ['masinhvien', 'mssv', 'masv'],
    'fullName': ['hovaten', 'hoten', 'hotendaydu', 'hovatendaydu'],
    'cccd': ['cccd', 'cancuoccongdan', 'socancuoc'],
    'academicYear': ['nienkhoa', 'khoa'],
    'phone': ['sodienthoai', 'sodienthoailienlac', 'dienthoai', 'sdt'],
    'email': ['email', 'diachiemail', 'emailtruong', 'emaildaihocyhanoieduvn'],
}
LABEL = {'studentId': 'Mã sinh viên', 'fullName': 'Họ và tên', 'cccd': 'CCCD', 'academicYear': 'Niên khóa', 'phone': 'Số điện thoại', 'email': 'Email'}
REQUIRED = {'CREATE': ['studentId', 'fullName', 'cccd', 'academicYear'], 'PRESERVE': ['email'], 'REVOKE': ['email']}


def cell_text(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _map_columns(header):
    """Ánh xạ tiêu đề cột trong tệp sang tên trường (không phân biệt dấu, hoa thường)."""
    col_of = {}
    for n, value in enumerate(header, start=1):
        if value is None:
            continue
        key = _norm(cell_text(value))
        for field, names in ALIASES.items():
            if key in names and field not in col_of:
                col_of[field] = n
    return col_of


HEADER_SCAN_ROWS = 15


def _split_header(it):
    """Tìm dòng tiêu đề cột: biểu mẫu QT.09 có tên trường, đơn vị, tên danh sách nằm phía trên bảng.
    Trả (ánh xạ cột, iterator (số dòng Excel, giá trị) của phần dữ liệu)."""
    head = list(islice(it, HEADER_SCAN_ROWS))
    maps = [_map_columns(r) for r in head]
    at = max(range(len(maps)), key=lambda i: len(maps[i]), default=0)  # bằng nhau thì lấy dòng trên cùng
    return (maps[at] if maps else {}), enumerate(chain(head[at + 1:], it), start=at + 2)


def _check_template(col_of, type_):
    is_m01 = type_ == 'CREATE'
    if is_m01 and 'email' in col_of and 'cccd' not in col_of:
        raise AppError('E-TEMPLATE', 'Bạn đang ở chức năng Khởi tạo nhưng tệp có cấu trúc mẫu M.02. Hãy chọn tệp M.01 hoặc chuyển sang chức năng Bảo lưu/Thu hồi.')
    if not is_m01 and 'cccd' in col_of:  # M.02 cũng có cột Niên khóa, chỉ M.01 có CCCD
        raise AppError('E-TEMPLATE', 'Bạn đang ở chức năng Bảo lưu/Thu hồi nhưng tệp có cấu trúc mẫu M.01. Hãy chọn tệp M.02 hoặc chuyển sang chức năng Khởi tạo.')
    missing = [f for f in REQUIRED[type_] if f not in col_of]
    if missing:
        label = LABEL[missing[0]]
        raise AppError('E-COLUMN', f'Tệp thiếu cột "{label}". Tải mẫu {"M.01" if is_m01 else "M.02"} tại liên kết "Tải mẫu", bổ sung cột rồi tải lại.', {'column': label})


_OLE_MAGIC = bytes([0xD0, 0xCF, 0x11, 0xE0])  # tệp .xls (Excel 97-2003) bị đổi đuôi thành .xlsx


def _sheet_rows(content):
    """Trả về iterator các dòng (tuple giá trị ô) của trang tính đầu tiên, đọc theo luồng."""
    if content[:4] == _OLE_MAGIC:
        raise AppError('E-FILE-FORMAT', 'Nội dung tệp là định dạng Excel cũ (.xls). Hãy mở tệp bằng Excel, chọn File > Save As > Excel Workbook (.xlsx) rồi tải lại.')
    wb = load_workbook(BytesIO(content), data_only=True, read_only=True)  # đọc theo luồng, không nạp cả tệp vào bộ nhớ
    try:
        if not wb.worksheets:
            raise AppError('E-FILE-FORMAT')
        yield from wb.worksheets[0].iter_rows(values_only=True)
    finally:
        wb.close()


def read_list(content, type_):
    """Đọc tệp Excel thành danh sách dòng theo mẫu của type_. Ném AppError nếu sai mẫu hoặc thiếu cột."""
    try:
        col_of, data = _split_header(iter(_sheet_rows(content)))
    except AppError:
        raise
    except Exception:
        raise AppError('E-FILE-FORMAT') from None
    _check_template(col_of, type_)
    rows = []
    for row_no, values in data:
        rec = {'rowNo': row_no}
        for f in ALIASES:
            col = col_of.get(f)
            rec[f] = cell_text(values[col - 1]) if col and col - 1 < len(values) else ''
        if any(rec[f] for f in ALIASES):
            rows.append(rec)
    return rows


def _save(wb):
    for row in wb.active.iter_rows():
        for cell in row:
            if cell.data_type == 'f':  # dữ liệu bắt đầu bằng "=" là văn bản, không phải công thức
                cell.data_type = 's'
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _header(ws, columns):
    ws.append([h for h, _ in columns])
    for i, (_, width) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for cell in ws[1]:
        cell.font = Font(bold=True)


# Nhãn tiếng Việt trong tệp xuất, trùng với nhãn trên giao diện (frontend/src/api.js)
ACTION_VI = {'CREATED': 'Khởi tạo tài khoản', 'PRESERVED': 'Bảo lưu', 'NOTICE_SENT': 'Gửi thông báo PL.01', 'DELETED': 'Xóa tài khoản'}
RESULT_VI = {'SUCCESS': 'Thành công', 'FAILED': 'Thất bại'}


def write_record(process_type, details, handled_by=''):
    """Tạo tệp Excel xuất hồ sơ theo cột mẫu M.01 (CREATE) hoặc M.02 (PRESERVE/REVOKE) kèm thao tác, kết quả và người xử lý."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Hồ sơ'
    m01 = process_type == 'CREATE'
    if m01:
        _header(ws, [('STT', 6), ('Mã sinh viên', 16), ('Họ và tên', 28), ('CCCD', 16), ('Niên khóa', 14), ('Số điện thoại', 16), ('Email', 34), ('Thao tác', 22), ('Kết quả', 12), ('Ghi chú', 40), ('Người xử lý', 26)])
    else:
        _header(ws, [('STT', 6), ('Mã sinh viên', 16), ('Họ và tên', 28), ('Email', 34), ('Niên khóa', 14), ('Thao tác', 22), ('Kết quả', 12), ('Ghi chú', 40), ('Người xử lý', 26)])
    for i, d in enumerate(details, start=1):
        action, result = ACTION_VI[d['action']], RESULT_VI[d['result']]
        if m01:
            ws.append([i, d.get('studentId'), d.get('fullName'), d.get('cccd'), d.get('academicYear'), d.get('phone') or '', d.get('emailAddress') or '',
                       action, result, d.get('note') or '', handled_by])
        else:
            ws.append([i, d.get('studentId'), d.get('fullName'), d.get('emailAddress') or '', d.get('academicYear'), action, result, d.get('note') or '', handled_by])
    return _save(wb)


def write_template(type_):
    """Tạo tệp mẫu M.01 hoặc M.02 rỗng (liên kết "Tải mẫu")."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'M.01' if type_ == 'CREATE' else 'M.02'
    heads = ['STT', 'Mã sinh viên', 'Họ và tên', 'CCCD', 'Niên khóa', 'Số điện thoại'] if type_ == 'CREATE' else ['STT', 'Mã sinh viên', 'Họ và tên', 'Email', 'Niên khóa']
    _header(ws, [(h, 20) for h in heads])
    return _save(wb)


def write_credentials(rows):
    """Danh sách tài khoản vừa khởi tạo kèm mật khẩu ban đầu (theo cột mẫu M.01: Email, Password) để giao sinh viên."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Tài khoản'
    _header(ws, [('STT', 6), ('Mã sinh viên', 14), ('Họ và tên', 26), ('Niên khóa', 12), ('Email', 34), ('Mật khẩu ban đầu', 18)])
    for i, r in enumerate(rows, 1):
        ws.append([i, r['studentId'], r['fullName'], r['academicYear'], r['emailAddress'], r['initialPassword']])
    ws.append([])
    ws.append(['Sinh viên phải đổi mật khẩu ở lần đăng nhập đầu tiên. Không chia sẻ tệp này ra ngoài.'])
    return _save(wb)
