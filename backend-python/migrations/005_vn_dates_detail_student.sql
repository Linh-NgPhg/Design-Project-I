-- Ngày nghiệp vụ tính theo giờ Việt Nam (UTC+7); CSDL lưu thời điểm theo UTC nên cộng 7 giờ trước khi lấy ngày (SR-F04, DR-04, DR-05).
ALTER TABLE email_account MODIFY COLUMN scheduled_deletion_date DATE AS (DATE(notice_sent_at + INTERVAL 7 HOUR + INTERVAL 30 DAY)) STORED;
ALTER TABLE work_record MODIFY COLUMN retention_until DATE AS (DATE(archived_at + INTERVAL 7 HOUR + INTERVAL 5 YEAR)) STORED;
-- Dòng thất bại có thể không gắn với sinh viên nào trong CSDL (ví dụ CCCD đã thuộc sinh viên khác); lý do ghi ở cột note.
ALTER TABLE work_record_detail MODIFY COLUMN student_id VARCHAR(20) NULL;
