from ..errors import AppError
from .email_system_gateway import AddressTaken


class MockEmailSystemAdapter:
    """Bản giả lập trong bộ nhớ; có thể bơm lỗi để kiểm thử (QS-04, R-03)."""

    def __init__(self):
        self.accounts = {}
        self.fail_for = set()
        self.down = False
        self.calls = []

    def _check(self, email):
        if self.down or email in self.fail_for:
            raise AppError('E-EMAIL-SYSTEM')

    def create_account(self, email, full_name, student_id, initial_password=None):
        self.calls.append(('create', email))
        self._check(email)
        if email in self.accounts and self.accounts[email]['studentId'] != student_id:
            raise AddressTaken(email)
        if email not in self.accounts:
            self.accounts[email] = {'fullName': full_name, 'studentId': student_id, 'state': 'ACTIVE'}
        return {'email': email}

    def preserve_account(self, email):
        self.calls.append(('preserve', email))
        self._check(email)
        if email in self.accounts:
            self.accounts[email]['state'] = 'PRESERVED'

    def delete_account(self, email):
        self.calls.append(('delete', email))
        self._check(email)
        self.accounts.pop(email, None)

    def exists(self, email):
        self._check(email)
        return email in self.accounts
