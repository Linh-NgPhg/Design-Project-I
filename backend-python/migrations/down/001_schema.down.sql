-- Xóa theo thứ tự ngược của khóa ngoại. CẢNH BÁO: mất toàn bộ dữ liệu; hãy sao lưu trước (python -m scripts.backup).
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS work_record_detail;
DROP TABLE IF EXISTS work_record;
DROP TABLE IF EXISTS job;
DROP TABLE IF EXISTS notification;
DROP TABLE IF EXISTS import_error;
DROP TABLE IF EXISTS import_row;
DROP TABLE IF EXISTS import_batch;
DROP TABLE IF EXISTS decision;
DROP TABLE IF EXISTS email_account;
DROP TABLE IF EXISTS student;
DROP TABLE IF EXISTS admin_staff;
