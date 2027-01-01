"""
Hợp đồng giao diện IEmailSystemGateway (Dependency Inversion): Service chỉ phụ thuộc vào hợp đồng này,
không biết hệ thống email thật hay bản giả lập. Mọi bản cài đặt phải lũy đẳng:
 - create_account(email, full_name, student_id, initial_password) -> {'email': email}
   (tạo lại tài khoản của chính sinh viên đó không lỗi; địa chỉ đang thuộc người khác thì ném AddressTaken;
    hệ thống email bắt đổi mật khẩu ở lần đăng nhập đầu)
 - preserve_account(email) -> None
 - delete_account(email)   -> None                                     (xóa tài khoản không còn tồn tại không lỗi)
 - exists(email) -> bool
Lỗi kết nối phải ném AppError('E-EMAIL-SYSTEM').
"""
from typing import Protocol

METHODS = ['create_account', 'preserve_account', 'delete_account', 'exists']


class AddressTaken(Exception):
    """Địa chỉ đã thuộc một người khác trên hệ thống email (ví dụ tài khoản có từ trước khi dùng website)."""


class IEmailSystemGateway(Protocol):
    def create_account(self, email: str, full_name: str, student_id: str, initial_password: str | None = None) -> dict: ...
    def preserve_account(self, email: str) -> None: ...
    def delete_account(self, email: str) -> None: ...
    def exists(self, email: str) -> bool: ...


class IMailSender(Protocol):
    def send(self, to: str, subject: str, text: str) -> None: ...


def assert_gateway(g):
    for m in METHODS:
        if not callable(getattr(g, m, None)):
            raise TypeError(f'IEmailSystemGateway thiếu phương thức {m}')
    return g
