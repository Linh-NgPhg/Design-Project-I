"""Quản lý cán bộ (chỉ quản trị viên): thêm, khóa/mở khóa, cấp quyền quản trị, cấp lại mật khẩu.
Không có chức năng xóa: cán bộ gắn với hồ sơ công việc và nhật ký phải lưu 5 năm, nên chỉ khóa."""
import re

from ..errors import AppError
from ..util.vn import generate_initial_password
from .auth_service import AuthService

_EMAIL = re.compile(r'[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+')


class StaffService:
    def __init__(self, repos):
        self.repos = repos

    @staticmethod
    def _view(s):
        return {k: s[k] for k in ('staffId', 'email', 'fullName', 'isActive', 'isAdmin', 'mustChangePassword')}

    def list(self):
        return [self._view(s) for s in self.repos.list_staff()]

    def create(self, actor, email, full_name, is_admin=False, ip=None):
        """Trả cán bộ mới kèm mật khẩu tạm; mật khẩu tạm chỉ xuất hiện một lần này, CSDL chỉ lưu dạng băm."""
        email, full_name = str(email or '').strip().lower(), ' '.join(str(full_name or '').split())
        if len(email) > 100 or not _EMAIL.fullmatch(email):
            raise AppError('E-INPUT', 'Email không đúng định dạng. Ví dụ: canbo@daihocyhanoi.edu.vn.')
        if not 1 <= len(full_name) <= 100:
            raise AppError('E-INPUT', 'Họ và tên đang để trống hoặc dài quá 100 ký tự.')
        password = generate_initial_password()
        password_hash = AuthService.hash(password)

        def tx_fn(tx):
            self._require_admin(tx, actor)
            if tx.find_staff_by_email(email):
                raise AppError('E-INPUT', f'Email {email} đã có tài khoản cán bộ. Kiểm tra lại trong danh sách.')
            staff_id = tx.create_staff({'email': email, 'fullName': full_name, 'passwordHash': password_hash, 'isAdmin': is_admin is True, 'mustChangePassword': True})
            tx.add_audit({'staffId': actor['staffId'], 'action': 'CREATE_STAFF', 'target': f'staff {staff_id} {email}', 'ip': ip})
            return tx.find_staff_by_id(staff_id)

        return {**self._view(self.repos.transaction(tx_fn)), 'temporaryPassword': password}

    def update(self, actor, staff_id, patch, ip=None):
        """patch gồm isActive và/hoặc isAdmin. Không tự đổi quyền của chính mình nên luôn còn ít nhất một quản trị viên."""
        patch = {k: patch[k] for k in ('isActive', 'isAdmin') if isinstance(patch.get(k), bool)}
        if not patch:
            raise AppError('E-INPUT', 'Không có thay đổi hợp lệ.')
        return self._change(actor, staff_id, patch, 'UPDATE_STAFF', ' '.join(f'{k}={v}' for k, v in patch.items()), ip)

    def reset_password(self, actor, staff_id, ip=None):
        password = generate_initial_password()
        out = self._change(actor, staff_id, {'passwordHash': AuthService.hash(password), 'mustChangePassword': True}, 'RESET_STAFF_PASSWORD', '', ip)
        return {**out, 'temporaryPassword': password}

    def _change(self, actor, staff_id, patch, action, note, ip):
        if staff_id == actor['staffId']:
            raise AppError('E-INPUT', 'Không thể tự khóa, tự đổi quyền hoặc cấp lại mật khẩu cho chính mình. Dùng mục "Đổi mật khẩu" hoặc nhờ quản trị viên khác.')

        def tx_fn(tx):
            self._require_admin(tx, actor)
            if not tx.find_staff_by_id(staff_id):
                raise AppError('E-NOT-FOUND', 'Không tìm thấy cán bộ.')
            tx.update_staff(staff_id, patch)
            tx.add_audit({'staffId': actor['staffId'], 'action': action, 'target': f'staff {staff_id} {note}'.strip(), 'ip': ip})
            return self._view(tx.find_staff_by_id(staff_id))

        return self.repos.transaction(tx_fn)

    @staticmethod
    def _require_admin(tx, actor):
        """Kiểm tra lại trong giao dịch (có khóa dòng): hai quản trị viên không thể đồng thời khóa lẫn nhau."""
        if actor['staffId'] not in tx.lock_active_admin_ids():
            raise AppError('E-FORBIDDEN', 'Chỉ quản trị viên mới được quản lý cán bộ.')
