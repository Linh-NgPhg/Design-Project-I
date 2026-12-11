# Website Quản lý Tài khoản Email sinh viên (HMU)

khởi tạo, bảo lưu, thu hồi tài khoản email `@daihocyhanoi.edu.vn` từ danh sách Excel (M.01, M.02), gửi thư PL.01,
xóa tài khoản sau 30 ngày và lưu hồ sơ công việc chỉ đọc 5 năm.

**Công nghệ:** Python 3.10+ (Flask + waitress, openpyxl, PyMySQL, bcrypt, APScheduler), React (Vite), MySQL 8 (InnoDB), Docker.

> Kịch bản bấm thử từng bước trên giao diện (kèm bộ tệp thử): xem **[HUONG-DAN-CHAY-THU.html](HUONG-DAN-CHAY-THU.html)** (mở bằng trình duyệt, tick được từng bước).

> Backend viết bằng Python (thư mục `backend-python/`). Giao diện React đã được build sẵn trong `frontend/dist`,
> nên chỉ cần Python để chạy; Node.js chỉ cần khi sửa giao diện và build lại.

http://localhost:8080 (đăng nhập: canbo@daihocyhanoi.edu.vn / Passw0rd!).

## Chạy thử nhanh (không cần MySQL)

```bash
cd backend-python
python -m venv .venv
.venv/Scripts/activate            # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python -m scripts.make_samples    # tạo samples/M01_mau.xlsx (dữ liệu giả) để thử luồng Khởi tạo
```

## Chạy với MySQL cài trực tiếp trên máy (không cần Docker)

1. Cài MySQL Server 8 (đặt mật khẩu cho `root`), bảo đảm dịch vụ đang chạy.
2. `copy .env.example .env`, sửa `DB_PASSWORD` thành mật khẩu root.

Làm thủ công: `python -m scripts.migrate`, `python -m scripts.seed_admin`, `python -m eam.worker`, `python -m eam.server`.
Sao lưu CSDL trước khi phát hành (cần `mysqldump` trong PATH): `python -m scripts.backup`.

## Chạy đầy đủ với Docker (api + worker + MySQL)


Làm thủ công:

```bash
cp .env.example .env            # nên đổi SESSION_SECRET, DB_PASSWORD
# đổi tài khoản mặc định: thêm ADMIN_EMAIL=..., ADMIN_PASSWORD=... vào .env trước khi chạy lần đầu
# mở http://localhost:8080
python backend-python/scripts/e2e_check.py   # kiểm tra tự động cả luồng qua API (cần .venv; tạo dữ liệu thử E2E... trong CSDL)
```

## Phát triển

```bash
cd backend-python && pip install -r requirements-dev.txt
pytest                                       # test với repository bộ nhớ; test MySQL tự bỏ qua nếu không bật
pytest --cov=eam.services --cov-branch       # độ phủ của tầng Service (CI yêu cầu tối thiểu 70%)
ruff check .                                 # lint
cd frontend && npm ci && npm run dev         # chỉ khi sửa giao diện: http://localhost:5173, proxy /api -> :8080
                                             # build lại: npm run build (rồi có thể xóa frontend/node_modules)
```
Kiểm thử trên MySQL thật (ràng buộc CHECK, trigger hồ sơ chỉ đọc, cột sinh tự động, giao dịch):
tạo một CSDL thử mới, rồi `DB_NAME=email_mgmt_test python -m scripts.migrate && TEST_MYSQL=1 DB_NAME=email_mgmt_test pytest -k mysql`.


```
backend-python/eam/
  routes/ controllers/      Route -> Controller (không chứa nghiệp vụ)
  middleware/               xác thực phiên, nhận tệp tải lên, xử lý lỗi tập trung, kho phiên
  services/                 AuthService, ImportService, AccountService, NotificationService,
                            RevocationService, DeletionScheduler, WorkRecordService, JobService/JobWorker
  repositories/             MySqlRepos (thật) và MemoryRepos (kiểm thử/demo) cùng hợp đồng
  integration/              IEmailSystemGateway: EmailSystemAdapter (thật) | MockEmailSystemAdapter;
                            IMailSender: SmtpMailSender | MockMailSender; adapter_factory (EMAIL_MODE)
  server.py  worker.py      API (python -m eam.server) và worker (python -m eam.worker: hàng đợi job +
frontend/src/pages/         Đăng nhập, Tổng quan, luồng 3 bước (Khởi tạo/Bảo lưu/Thu hồi), Thu hồi, Tài khoản, Hồ sơ
```

## API (tiền tố `/api/v1`)
`GET /revocations[/{id}]`, `POST /revocations/{id}/notifications[/retry]`; `GET /jobs/{id}`;
`GET /accounts[/{id}]`; `GET /dashboard` (màn hình Tổng quan); `GET /metrics` (dạng Prometheus, cần đăng nhập); `GET /work-records[/{id}[/export|/decision]]`; `GET /templates/{CREATE|PRESERVE|REVOKE}`.
Lỗi trả dạng `{ "error": { "code": "E-…", "message": "…" } }` theo danh mục lỗi của báo cáo.

## Cấu hình

## Hạn chế đã biết
- Phiên đăng nhập lưu trong bộ nhớ tiến trình (đủ cho một instance); khi chạy nhiều instance cần session store dùng chung (ví dụ Redis/MySQL).
- Hồ sơ chỉ đọc được bảo vệ bằng trigger và quyền: dùng tài khoản CSDL ứng dụng theo `migrations/grants.sql`, không dùng root khi vận hành thật.

- **Log JSON** có `ts, level, event, batchId, jobId, reason`; không ghi CCCD và mật khẩu.
- **Mã tương quan:** mỗi yêu cầu có `X-Request-Id` (nhận từ client hoặc tự sinh), được lưu vào `job.correlation_id`, nên log của API,
  worker và adapter cùng mang `correlationId` để lần theo một yêu cầu.
- **Metrics:** `GET /api/v1/metrics` trả `import_validate_seconds`, `jobs_total{type,status}`, `notices_total{result}`, `account_deletions_total`.
- **HTTPS:** đặt proxy HTTPS (nginx/Caddy) phía trước cổng 8080 và đặt `COOKIE_SECURE=true`.
