-- Tạo lại bảng rỗng của 004; mật khẩu cũ không khôi phục được (không ảnh hưởng: mật khẩu ban đầu là mã sinh viên)
CREATE TABLE initial_credential (
  email_id INT PRIMARY KEY,
  batch_id INT NOT NULL,
  initial_password VARCHAR(32) NOT NULL,
  created_at DATETIME NOT NULL,
  CONSTRAINT fk_cred_email FOREIGN KEY (email_id) REFERENCES email_account (email_id) ON DELETE RESTRICT,
  CONSTRAINT fk_cred_batch FOREIGN KEY (batch_id) REFERENCES import_batch (batch_id) ON DELETE RESTRICT,
  INDEX idx_cred_batch (batch_id)
) ENGINE=InnoDB;
