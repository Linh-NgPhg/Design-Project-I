-- Mật khẩu ban đầu của tài khoản vừa khởi tạo, để cán bộ xuất danh sách giao sinh viên (cột Password mẫu M.01).
-- Hệ thống email bắt sinh viên đổi mật khẩu ở lần đăng nhập đầu, nên mật khẩu này hết hiệu lực sau lần đăng nhập đó.
CREATE TABLE initial_credential (
  email_id INT PRIMARY KEY,
  batch_id INT NOT NULL,
  initial_password VARCHAR(32) NOT NULL,
  created_at DATETIME NOT NULL,
  CONSTRAINT fk_cred_email FOREIGN KEY (email_id) REFERENCES email_account (email_id) ON DELETE RESTRICT,
  CONSTRAINT fk_cred_batch FOREIGN KEY (batch_id) REFERENCES import_batch (batch_id) ON DELETE RESTRICT,
  INDEX idx_cred_batch (batch_id)
) ENGINE=InnoDB;
