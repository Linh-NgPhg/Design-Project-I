"""Kho dữ liệu của hệ thống email mô phỏng (SQLite, tách riêng khỏi CSDL của website quản lý)."""
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS mail_user (
  email TEXT PRIMARY KEY,
  full_name TEXT NOT NULL,
  student_id TEXT,
  password_hash TEXT NOT NULL,
  must_change_password INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL DEFAULT 'ACTIVE',          -- ACTIVE | PRESERVED
  created_at TEXT NOT NULL,
  last_login_at TEXT
);
CREATE TABLE IF NOT EXISTS mail_message (
  message_id INTEGER PRIMARY KEY AUTOINCREMENT,
  to_email TEXT NOT NULL REFERENCES mail_user(email) ON DELETE CASCADE,
  sender TEXT NOT NULL,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  sent_at TEXT NOT NULL,
  is_read INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_message_to ON mail_message (to_email, sent_at);
"""


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class MailStore:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ':memory:':
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute('PRAGMA foreign_keys = ON')
        self._conn.executescript(SCHEMA)

    def close(self):
        with self._lock:
            self._conn.close()

    def _q(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
            self._conn.commit()
            return rows, cur

    # ---- người dùng
    def get_user(self, email):
        rows, _ = self._q('SELECT * FROM mail_user WHERE email = ?', (email,))
        return rows[0] if rows else None

    def create_user(self, email, full_name, student_id, password_hash, must_change=True):
        self._q('INSERT INTO mail_user (email, full_name, student_id, password_hash, must_change_password, created_at) VALUES (?,?,?,?,?,?)',
                (email, full_name, student_id, password_hash, 1 if must_change else 0, now_iso()))

    def set_state(self, email, state):
        self._q('UPDATE mail_user SET state = ? WHERE email = ?', (state, email))

    def set_password(self, email, password_hash):
        self._q('UPDATE mail_user SET password_hash = ?, must_change_password = 0 WHERE email = ?', (password_hash, email))

    def set_initial_password(self, email, password_hash):
        self._q('UPDATE mail_user SET password_hash = ? WHERE email = ? AND must_change_password = 1', (password_hash, email))

    def touch_login(self, email):
        self._q('UPDATE mail_user SET last_login_at = ? WHERE email = ?', (now_iso(), email))

    def delete_user(self, email):
        _, cur = self._q('DELETE FROM mail_user WHERE email = ?', (email,))
        return cur.rowcount > 0

    # ---- thư
    def add_message(self, to_email, sender, subject, body):
        _, cur = self._q('INSERT INTO mail_message (to_email, sender, subject, body, sent_at) VALUES (?,?,?,?,?)',
                         (to_email, sender, subject, body, now_iso()))
        return cur.lastrowid

    def list_messages(self, email):
        rows, _ = self._q('SELECT * FROM mail_message WHERE to_email = ? ORDER BY sent_at DESC, message_id DESC', (email,))
        return rows

    def get_message(self, email, message_id):
        rows, _ = self._q('SELECT * FROM mail_message WHERE to_email = ? AND message_id = ?', (email, message_id))
        return rows[0] if rows else None

    def mark_read(self, message_id):
        self._q('UPDATE mail_message SET is_read = 1 WHERE message_id = ?', (message_id,))
