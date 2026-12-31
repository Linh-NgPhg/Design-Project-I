"""Chạy các tệp migrations/NNN_*.sql theo thứ tự (bỏ qua những tệp đã chạy, ghi vào bảng schema_migrations).
Chạy lên:  python -m scripts.migrate
Chạy xuống một bước (rollback): python -m scripts.migrate --down   (dùng tệp migrations/down/NNN_*.down.sql)
"""
import re
import sys
from pathlib import Path

import pymysql

from eam.config import load
from eam.logger import ensure_utf8_stdout  # noqa: F401  (chuyển stdout sang UTF-8)

MIGRATIONS = Path(__file__).resolve().parent.parent / 'migrations'
DOWN = MIGRATIONS / 'down'


def statements(sql):
    # mỗi câu lệnh kết thúc bằng ';' ở cuối dòng; bỏ dòng chú thích
    text = '\n'.join(line for line in sql.split('\n') if not line.strip().startswith('--'))
    return [s.strip() for s in re.split(r';\s*\n', text) if s.strip()]


def migrate_down(cur):
    """Hoàn tác migration đã chạy gần nhất."""
    cur.execute('SELECT name FROM schema_migrations ORDER BY name DESC LIMIT 1')
    row = cur.fetchone()
    if not row:
        print('Không có migration nào để hoàn tác')
        return
    name = row[0]
    down_file = DOWN / name.replace('.sql', '.down.sql')
    if not down_file.is_file():
        raise SystemExit(f'Không có tệp hoàn tác {down_file.name}')
    for s in statements(down_file.read_text(encoding='utf-8').replace('\r\n', '\n')):
        cur.execute(s)
    cur.execute('DELETE FROM schema_migrations WHERE name = %s', [name])
    print('reverted', name)


def main(down=False):
    cfg = load().db
    conn = pymysql.connect(host=cfg.host, port=cfg.port, user=cfg.user, password=cfg.password, charset='utf8mb4', autocommit=True)
    try:
        with conn.cursor() as cur:
            # api và worker cùng chạy migrate khi khởi động: chỉ một tiến trình được đổi lược đồ tại một thời điểm
            cur.execute('SELECT GET_LOCK(%s, 120)', [f'{cfg.database}.migrate'[:64]])
            if cur.fetchone()[0] != 1:
                raise SystemExit('Một tiến trình khác đang migrate quá lâu, hãy thử lại.')
            cur.execute(f'CREATE DATABASE IF NOT EXISTS `{cfg.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            cur.execute(f'USE `{cfg.database}`')
            cur.execute('CREATE TABLE IF NOT EXISTS schema_migrations (name VARCHAR(100) PRIMARY KEY, applied_at DATETIME NOT NULL)')
            if down:
                migrate_down(cur)
                return
            for f in sorted(p for p in MIGRATIONS.iterdir() if re.fullmatch(r'\d+_.*\.sql', p.name)):
                cur.execute('SELECT 1 FROM schema_migrations WHERE name = %s', [f.name])
                if cur.fetchone():
                    print('skip', f.name)
                    continue
                text = f.read_text(encoding='utf-8').replace('\r\n', '\n')
                text = re.sub(r'^CREATE DATABASE.*\n|^USE .*\n', '', text, flags=re.MULTILINE)
                for s in statements(text):
                    cur.execute(s)  # DDL tự commit; mỗi tệp chỉ chạy một lần nhờ schema_migrations
                cur.execute('INSERT INTO schema_migrations VALUES (%s, UTC_TIMESTAMP())', [f.name])
                print('applied', f.name)
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        main(down='--down' in sys.argv[1:])
    except Exception as e:
        print(e, file=sys.stderr)
        sys.exit(1)
