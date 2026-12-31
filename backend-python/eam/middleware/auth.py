from functools import wraps

from flask import g, request

from ..errors import AppError
from .session_store import COOKIE_NAME


def _deny(repos, staff_id, code, detail=None):
    """QS-05: yêu cầu trái phép bị chặn và ghi nhật ký kiểm toán (trừ /auth/me: giao diện gọi khi mở trang để biết đã đăng nhập chưa)."""
    if request.path.rstrip('/') != '/api/v1/auth/me':
        repos.add_audit({'staffId': staff_id, 'action': 'ACCESS_DENIED', 'target': f'{request.method} {request.path}'[:200], 'ip': request.remote_addr})
    raise AppError(code, detail)


def require_auth(repos, sessions, admin=False, allow_temporary_password=False):
    """Chỉ cán bộ đã đăng nhập và còn quyền mới truy cập được API (NF-02, QS-05)."""
    def decorator(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            sid = request.cookies.get(COOKIE_NAME)
            staff_id = sessions.get(sid) if sid else None
            if not staff_id:
                _deny(repos, None, 'E-SESSION')
            staff = repos.find_staff_by_id(staff_id)
            if not staff:
                _deny(repos, None, 'E-SESSION')
            if not staff['isActive']:
                _deny(repos, staff['staffId'], 'E-FORBIDDEN')
            if staff['mustChangePassword'] and not allow_temporary_password:
                raise AppError('E-PASSWORD-CHANGE')
            if admin and not staff['isAdmin']:
                _deny(repos, staff['staffId'], 'E-FORBIDDEN', 'Chỉ quản trị viên mới được quản lý cán bộ.')
            g.staff = staff
            return view(*args, **kwargs)
        return guarded
    return decorator
