import re

import bcrypt

from ..errors import AppError


def _pw(password):
    # bcrypt chỉ dùng 72 byte đầu (giống bcryptjs); cắt trước để thư viện không báo lỗi với mật khẩu dài.
    return str(password).encode('utf-8')[:72]


def _check_new_password(new, current):
    if len(new) < 8 or not (re.search(r'[a-z]', new) and re.search(r'[A-Z]', new) and re.search(r'[0-9]', new)):
        raise AppError('E-INPUT', 'Mật khẩu mới phải có ít nhất 8 ký tự, gồm chữ hoa, chữ thường và chữ số.')
    if len(new.encode('utf-8')) > 72:
        raise AppError('E-INPUT', 'Mật khẩu mới quá dài (tối đa 72 ký tự không dấu).')
    if new == current:
        raise AppError('E-INPUT', 'Mật khẩu mới phải khác mật khẩu hiện tại.')


class AuthService:
    def __init__(self, repos):
        self.repos = repos

    def login(self, email, password, ip=None):
        """
        Tiền điều kiện: email và password khác rỗng. Hậu điều kiện: trả thông tin cán bộ và ghi LOGIN_SUCCESS;
        ngược lại ném E-AUTH và ghi LOGIN_FAILED.
        """
        if not email or not password:
            raise AppError('E-AUTH')
        staff = self.repos.find_staff_by_email(str(email).strip().lower())
        ok = bool(staff) and staff['isActive'] and bcrypt.checkpw(_pw(password), staff['passwordHash'].encode('utf-8'))
        if not ok:
            self.repos.add_audit({'staffId': staff['staffId'] if staff else None, 'action': 'LOGIN_FAILED', 'target': str(email)[:200], 'ip': ip})
            raise AppError('E-AUTH')  # thông báo chung, không tiết lộ email hay mật khẩu sai
        self.repos.add_audit({'staffId': staff['staffId'], 'action': 'LOGIN_SUCCESS', 'ip': ip})
        return self.public_staff(staff)

    def change_password(self, staff, current, new, ip=None):
        """Hậu điều kiện: mật khẩu mới có hiệu lực, cờ buộc đổi mật khẩu được gỡ; lần đổi (kể cả thất bại) được ghi nhật ký."""
        current, new = str(current or ''), str(new or '')
        if not bcrypt.checkpw(_pw(current), staff['passwordHash'].encode('utf-8')):
            self.repos.add_audit({'staffId': staff['staffId'], 'action': 'CHANGE_PASSWORD_FAILED', 'ip': ip})
            raise AppError('E-INPUT', 'Mật khẩu hiện tại không đúng. Nhập lại, hoặc nhờ quản trị viên cấp lại mật khẩu nếu quên.')
        _check_new_password(new, current)
        password_hash = self.hash(new)

        def tx_fn(tx):
            tx.update_staff(staff['staffId'], {'passwordHash': password_hash, 'mustChangePassword': False})
            tx.add_audit({'staffId': staff['staffId'], 'action': 'CHANGE_PASSWORD', 'ip': ip})

        self.repos.transaction(tx_fn)

    @staticmethod
    def public_staff(s):
        return {k: s[k] for k in ('staffId', 'email', 'fullName', 'isAdmin', 'mustChangePassword')}

    @staticmethod
    def hash(password):
        return bcrypt.hashpw(_pw(password), bcrypt.gensalt(10)).decode('utf-8')
