"""Sao lưu CSDL bằng mysqldump trước khi phát hành.
Chạy: python -m scripts.backup [thư-mục-đích]   ->   backups/email_mgmt-YYYYmmdd-HHMMSS.sql
Cần có lệnh mysqldump trong PATH (đi kèm MySQL Server).
"""
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from eam.config import load
from eam.logger import ensure_utf8_stdout  # noqa: F401


def main():
    cfg = load().db
    exe = shutil.which('mysqldump')
    if not exe:
        raise SystemExit('Không tìm thấy mysqldump trong PATH. Cài MySQL Server hoặc thêm thư mục bin của MySQL vào PATH.')
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'backups')
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f'{cfg.database}-{datetime.now():%Y%m%d-%H%M%S}.sql'
    env = {**os.environ, 'MYSQL_PWD': cfg.password}  # truyền mật khẩu qua biến môi trường, không đưa lên dòng lệnh
    cmd = [exe, '-h', cfg.host, '-P', str(cfg.port), '-u', cfg.user, '--single-transaction', '--routines', '--triggers',
           '--default-character-set=utf8mb4', '--result-file', str(target), cfg.database]
    subprocess.run(cmd, check=True, env=env)
    print('Đã sao lưu:', target)


if __name__ == '__main__':
    main()
