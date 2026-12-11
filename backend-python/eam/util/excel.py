import re
from datetime import date, datetime
from io import BytesIO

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
    'cccd': ['cccd', 'cancuoccongdan', 'socancuoc'],
    'academicYear': ['nienkhoa', 'khoa'],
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


def _check_template(col_of, type_):
    is_m01 = type_ == 'CREATE'
    if is_m01 and 'email' in col_of and 'cccd' not in col_of:
        raise AppError('E-TEMPLATE', 'Bạn đang ở chức năng Khởi tạo nhưng tệp có cấu trúc mẫu M.02. Hãy chọn tệp M.01 hoặc chuyển sang chức năng Bảo lưu/Thu hồi.')
        raise AppError('E-TEMPLATE', 'Bạn đang ở chức năng Bảo lưu/Thu hồi nhưng tệp có cấu trúc mẫu M.01. Hãy chọn tệp M.02 hoặc chuyển sang chức năng Khởi tạo.')
    missing = [f for f in REQUIRED[type_] if f not in col_of]
    if missing:
        label = LABEL[missing[0]]
        raise AppError('E-COLUMN', f'Tệp thiếu cột "{label}". Tải mẫu {"M.01" if is_m01 else "M.02"} tại liên kết "Tải mẫu", bổ sung cột rồi tải lại.', {'column': label})




def _sheet_rows(content):
    if content[:4] == _OLE_MAGIC:
    wb = load_workbook(BytesIO(content), data_only=True, read_only=True)  # đọc theo luồng, không nạp cả tệp vào bộ nhớ
    if not wb.worksheets:
        raise AppError('E-FILE-FORMAT')
    return wb.worksheets[0].iter_rows(values_only=True)


def read_list(content, type_):
    """Đọc tệp Excel thành danh sách dòng theo mẫu của type_. Ném AppError nếu sai mẫu hoặc thiếu cột."""
    try:
    except AppError:
        raise
    except Exception:
        raise AppError('E-FILE-FORMAT') from None
    _check_template(col_of, type_)
    rows = []
        rec = {'rowNo': row_no}
        for f in ALIASES:
            col = col_of.get(f)
            rec[f] = cell_text(values[col - 1]) if col and col - 1 < len(values) else ''
        if any(rec[f] for f in ALIASES):
            rows.append(rec)
    return rows


def _save(wb):
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _header(ws, columns):
    ws.append([h for h, _ in columns])
    for i, (_, width) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for cell in ws[1]:
        cell.font = Font(bold=True)


    wb = Workbook()
    ws = wb.active
    ws.title = 'Hồ sơ'
    m01 = process_type == 'CREATE'
    if m01:
    else:
    for i, d in enumerate(details, start=1):
        if m01:
        else:
    return _save(wb)


def write_template(type_):
    """Tạo tệp mẫu M.01 hoặc M.02 rỗng (liên kết "Tải mẫu")."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'M.01' if type_ == 'CREATE' else 'M.02'
    _header(ws, [(h, 20) for h in heads])
    return _save(wb)
