-- Mã tương quan đi từ yêu cầu API vào job để lần theo một yêu cầu qua các tầng
ALTER TABLE job ADD COLUMN correlation_id VARCHAR(64) NULL;
