import bcrypt

from ..errors import AppError


def _pw(password):
    # bcrypt chỉ dùng 72 byte đầu (giống bcryptjs); cắt trước để thư viện không báo lỗi với mật khẩu dài.
    return str(password).encode('utf-8')[:72]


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

    @staticmethod
    def public_staff(s):
        return {k: s[k] for k in ('staffId', 'email', 'fullName')}

    @staticmethod
    def hash(password):
        return bcrypt.hashpw(_pw(password), bcrypt.gensalt(10)).decode('utf-8')
