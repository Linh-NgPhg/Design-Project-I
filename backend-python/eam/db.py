"""Pool kết nối MySQL (PyMySQL) an toàn đa luồng."""
import queue
import threading
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor


class Pool:
    def __init__(self, cfg, size=10):
        self.cfg = cfg
        self._idle = queue.LifoQueue()
        self._slots = threading.BoundedSemaphore(size)

    def new_connection(self):
        c = self.cfg
        return pymysql.connect(host=c.host, port=c.port, user=c.user, password=c.password, database=c.database, charset='utf8mb4',
                               autocommit=True, cursorclass=DictCursor, init_command="SET time_zone = '+00:00'")

    @contextmanager
    def connection(self):
        with self._slots:
            try:
                conn = self._idle.get_nowait()
                conn.ping(reconnect=True)
            except queue.Empty:
                conn = self.new_connection()
            broken = False
            try:
                yield conn
            except (pymysql.err.OperationalError, pymysql.err.InterfaceError):
                broken = True  # kết nối có thể đã hỏng: không trả lại pool
                raise
            finally:
                if broken:
                    conn.close()
                else:
                    self._idle.put(conn)

    def close(self):
        while True:
            try:
                self._idle.get_nowait().close()
            except queue.Empty:
                return


def create_pool(cfg):
    return Pool(cfg)
