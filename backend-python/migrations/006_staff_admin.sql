-- Quản lý cán bộ: quyền quản trị và buộc đổi mật khẩu ở lần đăng nhập đầu (tài khoản mới hoặc vừa được cấp lại mật khẩu)
ALTER TABLE admin_staff
  ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE;
-- Hệ thống đang chạy: cán bộ được tạo đầu tiên trở thành quản trị viên
UPDATE admin_staff SET is_admin = TRUE ORDER BY staff_id LIMIT 1;
