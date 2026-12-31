"""Tạo quản trị viên đầu tiên: ADMIN_EMAIL=... ADMIN_PASSWORD=... ADMIN_NAME="..." python -m scripts.seed_admin
Thêm --reset để đặt lại mật khẩu, mở khóa và cấp quyền quản trị cho tài khoản đã có (khi không còn quản trị viên nào đăng nhập được)."""
import os
import sys

from eam.config import load
from eam.db import create_pool
from eam.logger import ensure_utf8_stdout  # noqa: F401  (chuyển stdout sang UTF-8)
from eam.repositories.mysql_repos import MySqlRepos
from eam.services.auth_service import AuthService


def main():
    email = (os.environ.get('ADMIN_EMAIL') or '').lower()
    pw = os.environ.get('ADMIN_PASSWORD') or ''
    if not email or len(pw) < 8:
        print('Cần ADMIN_EMAIL và ADMIN_PASSWORD (từ 8 ký tự)', file=sys.stderr)
        sys.exit(1)
    pool = create_pool(load().db)
    repos = MySqlRepos(pool)
    try:
        staff = repos.find_staff_by_email(email)
        if staff and '--reset' in sys.argv[1:]:
            repos.update_staff(staff['staffId'], {'passwordHash': AuthService.hash(pw), 'isActive': True, 'isAdmin': True, 'mustChangePassword': False})
            repos.add_audit({'staffId': staff['staffId'], 'action': 'RESET_STAFF_PASSWORD', 'target': 'seed_admin --reset'})
            print('Đã đặt lại quản trị viên:', email)
        elif staff:
            print('Cán bộ đã tồn tại:', email)
        else:
            repos.create_staff({'email': email, 'passwordHash': AuthService.hash(pw), 'fullName': os.environ.get('ADMIN_NAME') or 'Cán bộ P.CNTT&TT', 'isAdmin': True})
            print('Đã tạo cán bộ:', email)
    finally:
        pool.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(e, file=sys.stderr)
        sys.exit(1)
