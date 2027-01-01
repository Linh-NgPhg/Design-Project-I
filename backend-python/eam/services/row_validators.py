"""Strategy: mỗi loại quy trình có một bộ kiểm tra dòng riêng; trả danh sách lỗi (rỗng nếu hợp lệ)."""
import re

from ..config import EMAIL_DOMAIN

STATUS_VI = {'ACTIVE': 'Đang hoạt động', 'PRESERVED': 'Đã bảo lưu', 'PENDING_DELETION': 'Chờ xóa', 'DELETED': 'Đã xóa'}
# Độ dài tối đa theo cột CSDL (migrations/001_schema.sql)
MAX_LEN = {'studentId': 20, 'cccd': 20, 'fullName': 100, 'academicYear': 20, 'phone': 15, 'email': 100}
_CCCD = re.compile(r'[0-9]{12}')
_PHONE = re.compile(r'[0-9+().\s-]{8,15}')


def _err(row_no, column, error_code, message):
    return {'rowNo': row_no, 'columnName': column, 'errorCode': error_code, 'message': message[:255]}


def _blank(n, label):
    return _err(n, label, 'E-ROW', f'Dòng {n}, cột "{label}": đang để trống. Điền {label.lower()} cho dòng này rồi tải lại tệp.')


def _too_long(r, key, label):
    n, size = r['rowNo'], len(r[key])
    return _err(n, label, 'E-ROW', f'Dòng {n}, cột "{label}": dài {size} ký tự, tối đa {MAX_LEN[key]} ký tự. Sửa lại rồi tải lại tệp.')


def _check_fields(r, errors):
    n = r['rowNo']
    for key, label in (('studentId', 'Mã sinh viên'), ('fullName', 'Họ và tên'), ('academicYear', 'Niên khóa')):
        if not r[key]:
            errors.append(_blank(n, label))
        elif len(r[key]) > MAX_LEN[key]:
            errors.append(_too_long(r, key, label))
    if not r['cccd']:
        errors.append(_blank(n, 'CCCD'))
    elif not _CCCD.fullmatch(r['cccd']):
        errors.append(_err(n, 'CCCD', 'E-ROW', f'Dòng {n}, cột "CCCD": phải gồm đúng 12 chữ số (đang là {len(r["cccd"])} ký tự). Sửa lại rồi tải lại tệp.'))
    if r['phone'] and not _PHONE.fullmatch(r['phone']):
        errors.append(_err(n, 'Số điện thoại', 'E-ROW', f'Dòng {n}, cột "Số điện thoại": không đúng định dạng. Sửa lại rồi tải lại tệp.'))


def _check_duplicates(r, seen_id, seen_cccd, errors):
    n = r['rowNo']
    for seen, key, label, col in ((seen_id, r['studentId'], 'mã sinh viên', 'Mã sinh viên'), (seen_cccd, r['cccd'], 'CCCD', 'CCCD')):
        if not key:
            continue
        if key in seen:
            errors.append(_err(n, col, 'E-DUP', f'Dòng {seen[key]} và dòng {n} trùng {label} {key}. Xóa một trong hai dòng rồi tải lại tệp.'))
        else:
            seen[key] = n


def _check_existing(r, repos, errors):
    n = r['rowNo']
    if r['studentId']:
        live = repos.find_live_account_by_student(r['studentId'])
        if live:
            errors.append(_err(n, 'Mã sinh viên', 'E-EXISTS', f'Sinh viên {r["studentId"]} đã có tài khoản {live["emailAddress"]} ({STATUS_VI[live["status"]]}). Xóa dòng {n} khỏi danh sách khởi tạo.'))
    if r['cccd'] and _CCCD.fullmatch(r['cccd']):
        other = repos.find_student_by_cccd(r['cccd'])
        if other and other['studentId'] != r['studentId']:
            errors.append(_err(n, 'CCCD', 'E-DUP', f'Dòng {n}: CCCD {r["cccd"]} đã thuộc sinh viên {other["studentId"]}. Kiểm tra lại CCCD hoặc mã sinh viên.'))


def validate_create(rows, repos):
    errors = []
    seen_id, seen_cccd = {}, {}
    for r in rows:
        _check_fields(r, errors)
        _check_duplicates(r, seen_id, seen_cccd, errors)
        _check_existing(r, repos, errors)
    return errors


def account_validator(allowed, action_vi):
    def validate(rows, repos):
        errors = []
        seen = {}
        for r in rows:
            n = r['rowNo']
            email = (r['email'] or '').lower()
            if not email:
                errors.append(_blank(n, 'Email'))
                continue
            if len(email) > MAX_LEN['email']:
                errors.append(_too_long(r, 'email', 'Email'))
                continue
            if not email.endswith(EMAIL_DOMAIN):
                errors.append(_err(n, 'Email', 'E-ROW', f'Dòng {n}, cột "Email": "{r["email"]}" không thuộc miền {EMAIL_DOMAIN}. Sửa lại rồi tải lại tệp.'))
                continue
            if email in seen:
                errors.append(_err(n, 'Email', 'E-DUP', f'Dòng {seen[email]} và dòng {n} trùng email {email}. Xóa một trong hai dòng rồi tải lại tệp.'))
                continue
            seen[email] = n
            acc = repos.find_account_by_address(email)
            if not acc:
                errors.append(_err(n, 'Email', 'E-NOT-FOUND', f'Không tìm thấy tài khoản {email} (dòng {n}). Đối chiếu cột Email trong tệp M.02 với đơn vị gửi danh sách.'))
            elif r['studentId'] and r['studentId'].upper() != acc['studentId'].upper():  # chặn bảo lưu, thu hồi nhầm người
                errors.append(_err(n, 'Mã sinh viên', 'E-ROW', f'Dòng {n}: email {email} thuộc sinh viên {acc["studentId"]}, không phải {r["studentId"][:20]}. Kiểm tra lại mã sinh viên hoặc email rồi tải lại tệp.'))
            elif acc['status'] not in allowed:
                errors.append(_err(n, 'Email', 'E-STATE', f'Tài khoản {email} đang ở trạng thái {STATUS_VI[acc["status"]]} nên không thể {action_vi}. Kiểm tra lại Quyết định với P.CTSV&KTX.'))
        return errors
    return validate


_VALIDATORS = {
    'CREATE': validate_create,
    'PRESERVE': account_validator(['ACTIVE'], 'bảo lưu'),
    'REVOKE': account_validator(['ACTIVE', 'PRESERVED'], 'thu hồi'),
}


def validator_for(type_):
    return _VALIDATORS[type_]
