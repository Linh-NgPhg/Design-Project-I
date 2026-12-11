"""Mã tương quan (correlation id): đi từ yêu cầu API vào job (cột job.correlation_id), worker, adapter và mọi dòng log."""
import contextvars
import secrets

_current = contextvars.ContextVar('eam_correlation_id', default=None)


def new_id():
    return secrets.token_hex(8)


def get():
    return _current.get()


def set_id(value):
    return _current.set(value)


def reset(token):
    _current.reset(token)
