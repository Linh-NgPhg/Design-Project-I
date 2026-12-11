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
            print('Cán bộ đã tồn tại:', email)
        else:
            print('Đã tạo cán bộ:', email)
    finally:
        pool.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(e, file=sys.stderr)
        sys.exit(1)
