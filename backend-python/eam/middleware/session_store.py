"""
Phiên đăng nhập lưu trong bộ nhớ tiến trình: cookie chỉ chứa mã phiên ngẫu nhiên.
Đủ cho một instance; khi chạy nhiều instance cần session store dùng chung (ví dụ Redis/MySQL).
"""
import secrets
import threading
import time

COOKIE_NAME = 'eam.sid'
MAX_AGE_SECONDS = 8 * 3600


class SessionStore:
    def __init__(self, max_age=MAX_AGE_SECONDS, now=time.monotonic):
        self.max_age = max_age
        self.now = now
        self._data = {}
        self._lock = threading.Lock()

    def create(self, staff_id):
        sid = secrets.token_urlsafe(32)
        with self._lock:
            t = self.now()
            self._data = {k: v for k, v in self._data.items() if v[1] > t}  # dọn phiên hết hạn
            self._data[sid] = (staff_id, t + self.max_age)
        return sid

    def get(self, sid):
        with self._lock:
            entry = self._data.get(sid)
            if not entry:
                return None
            if entry[1] <= self.now():
                del self._data[sid]
                return None
            return entry[0]

    def destroy_staff(self, staff_id):
        """Thu hồi mọi phiên của một cán bộ (khi đổi mật khẩu, cấp lại mật khẩu hoặc bị khóa)."""
        with self._lock:
            self._data = {k: v for k, v in self._data.items() if v[0] != staff_id}

    def destroy(self, sid):
        with self._lock:
            self._data.pop(sid, None)
