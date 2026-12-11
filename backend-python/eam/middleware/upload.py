"""Nhận tệp tải lên (multipart/form-data) vào bộ nhớ: trường 'file' (danh sách Excel) và 'decision' (Quyết định .pdf)."""
from dataclasses import dataclass

from flask import request


@dataclass
class UploadedFile:
    original_name: str
    content: bytes

    @property
    def size(self):
        return len(self.content)


def uploaded_file(field):
    f = request.files.get(field)
    if f is None:
        return None
    return UploadedFile(original_name=f.filename or '', content=f.read())


def max_request_bytes(config):
    """Giới hạn cả yêu cầu: hai tệp (danh sách + Quyết định) và phần trường biểu mẫu."""
    return config.max_upload_bytes * 2 + 1024 * 1024
