-- Lệnh cuối báo lỗi nếu đã có dòng hồ sơ không gắn sinh viên (hồ sơ chỉ đọc nên không tự xóa).
ALTER TABLE email_account MODIFY COLUMN scheduled_deletion_date DATE AS (DATE(notice_sent_at + INTERVAL 30 DAY)) STORED;
ALTER TABLE work_record MODIFY COLUMN retention_until DATE AS (DATE(archived_at + INTERVAL 5 YEAR)) STORED;
ALTER TABLE work_record_detail MODIFY COLUMN student_id VARCHAR(20) NOT NULL;
