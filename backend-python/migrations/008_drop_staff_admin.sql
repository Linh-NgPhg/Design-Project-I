-- Website chỉ dùng một tài khoản cán bộ: bỏ quyền quản trị và cờ buộc đổi mật khẩu thêm ở 006.
ALTER TABLE admin_staff DROP COLUMN is_admin, DROP COLUMN must_change_password;
