import json
import urllib.error
import urllib.request
from urllib.parse import quote

from ..errors import AppError


def urllib_fetch(url, method, headers, body, timeout=15):
    """Gọi HTTP và trả mã trạng thái; lỗi kết nối được ném ra."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status
    except urllib.error.HTTPError as e:
        return e.code


class EmailSystemAdapter:
    """
    fetch_impl(url, method, headers, body) -> mã trạng thái HTTP (int).
    """

    def __init__(self, api_url, api_token, fetch_impl=urllib_fetch):
        if not api_url:
            raise ValueError('SCHOOL_API_URL chưa được cấu hình')
        self.base = api_url.rstrip('/')
        self.token = api_token
        self.fetch = fetch_impl

    def _call(self, method, path, body=None, ok_statuses=(200, 201, 204)):
        headers = {'Content-Type': 'application/json', 'Authorization': f'Bearer {self.token}'}
        data = json.dumps(body).encode('utf-8') if body else None
        try:
            status = self.fetch(self.base + path, method, headers, data)
        except Exception:
            raise AppError('E-EMAIL-SYSTEM') from None
        if status not in ok_statuses:
            raise AppError('E-EMAIL-SYSTEM')
        return status

    @staticmethod
    def _path(email):
        return f"/accounts/{quote(email, safe='')}"

        return {'email': email}

    def preserve_account(self, email):
        self._call('POST', self._path(email) + '/preserve')

    def delete_account(self, email):
        self._call('DELETE', self._path(email), None, (200, 204, 404))

    def exists(self, email):
        return self._call('GET', self._path(email), None, (200, 404)) == 200
