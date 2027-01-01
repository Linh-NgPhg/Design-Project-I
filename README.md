# Website Quản lý Tài khoản Email sinh viên (HMU)

Mã nguồn của Đồ án Thiết kế I "Website quản lý tài khoản email", hiện thực thiết kế trong báo cáo (quy trình QT.09.CNTT&TT):
khởi tạo, bảo lưu, thu hồi tài khoản email `@daihocyhanoi.edu.vn` từ danh sách Excel (M.01, M.02), gửi thư PL.01,
xóa tài khoản sau 30 ngày và lưu hồ sơ công việc chỉ đọc 5 năm.

**Công nghệ:** Python 3.10+ (Flask + waitress, openpyxl, PyMySQL, bcrypt, APScheduler), React (Vite), MySQL 8 (InnoDB), Docker.

> Kịch bản bấm thử từng bước trên giao diện (kèm bộ tệp thử): xem **[HUONG-DAN-CHAY-THU.html](HUONG-DAN-CHAY-THU.html)** (mở bằng trình duyệt, tick được từng bước).

> Backend viết bằng Python (thư mục `backend-python/`). Giao diện React đã được build sẵn trong `frontend/dist`,
> nên chỉ cần Python để chạy; Node.js chỉ cần khi sửa giao diện và build lại.

**Chạy nhanh trên Windows:** nhấp đúp `chay-tren-may/chay-thu.bat` (dữ liệu trong bộ nhớ, chỉ cần Python) hoặc `docker/chay-docker.bat` (đầy đủ với MySQL, cần Docker Desktop) rồi mở
http://localhost:8080 (đăng nhập: canbo@daihocyhanoi.edu.vn / Passw0rd!).

## Chạy thử nhanh (không cần MySQL)

```bash
cd backend-python
python -m venv .venv
.venv/Scripts/activate            # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python -m scripts.dev_memory      # http://localhost:8080 (cán bộ: canbo@daihocyhanoi.edu.vn / Passw0rd!) + webmail mô phỏng http://localhost:8081
python -m scripts.make_samples    # tạo samples/M01_mau.xlsx (dữ liệu giả) để thử luồng Khởi tạo
```
Chế độ này lưu dữ liệu trong bộ nhớ (mất khi tắt); hệ thống email là webmail mô phỏng chạy cùng tiến trình.

## Chạy với MySQL cài trực tiếp trên máy (không cần Docker)

1. Cài MySQL Server 8 (đặt mật khẩu cho `root`), bảo đảm dịch vụ đang chạy.
2. `copy .env.example .env`, sửa `DB_PASSWORD` thành mật khẩu root.
3. Nhấp đúp `chay-tren-may/chay-mysql.bat`: tự migrate, tạo cán bộ, chạy worker (cửa sổ riêng) và API.

Làm thủ công: `python -m scripts.migrate`, `python -m scripts.seed_admin`, `python -m webmail_sim`, `python -m eam.worker`, `python -m eam.server`.
Khi chạy thủ công, Python không tự đọc `.env`: cần đặt các biến trong `.env` thành biến môi trường trước (tệp `.bat` tự làm việc này). Đặt cả `EMAIL_MODE=school`; để `mock` thì thư chỉ được giả lập, không tới hộp thư sinh viên.
Hoàn tác migration gần nhất (rollback): `python -m scripts.migrate --down`.
Sao lưu CSDL trước khi phát hành (cần `mysqldump` trong PATH): `python -m scripts.backup`.

## Chạy đầy đủ với Docker (api + worker + MySQL)

Cách nhanh (Windows): mở Docker Desktop, đợi báo **Engine running**, rồi nhấp đúp **`docker/chay-docker.bat`**. Script tự tạo `.env`, build, chạy migration, tạo tài khoản cán bộ mặc định `canbo@daihocyhanoi.edu.vn` / `Passw0rd!` và mở trình duyệt.

Làm thủ công:

```bash
cp .env.example .env            # nên đổi DB_PASSWORD
docker compose -f docker/docker-compose.yml --env-file .env up -d --build   # tự chạy migration + tạo cán bộ mặc định khi khởi động
# đổi tài khoản mặc định: thêm ADMIN_EMAIL=..., ADMIN_PASSWORD=... vào .env trước khi chạy lần đầu
# mở http://localhost:8080
python backend-python/scripts/e2e_check.py   # kiểm tra tự động cả luồng qua API (cần .venv; tạo dữ liệu thử E2E... trong CSDL)
docker compose -p eam logs -f api   # xem log
docker compose -p eam down          # tắt (thêm -v để xóa cả dữ liệu MySQL)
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

## Webmail sinh viên mô phỏng (`backend-python/webmail_sim/`)

Trường dùng **Microsoft 365** cho email sinh viên (bản ghi MX của `daihocyhanoi.edu.vn` trỏ về Exchange Online). Không có quyền truy cập hệ thống thật,
nên `webmail_sim` **đóng vai hệ thống email của Trường** để chạy thử đầu cuối:

- **Admin API** (`/admin-api`, Bearer `SCHOOL_API_TOKEN`): `PUT|GET|DELETE /accounts/{email}`, `POST /accounts/{email}/preserve`, `POST /messages`. Tạo tài khoản trên địa chỉ đang thuộc sinh viên khác trả 409, website tự thử địa chỉ kế tiếp.
  Website quản lý gọi bằng chính `EmailSystemAdapter` và `SchoolApiMailSender` (chế độ `EMAIL_MODE=school`), không cần sửa logic nghiệp vụ.
- **Giao diện sinh viên** (http://localhost:8081): đăng nhập bằng email được cấp và mật khẩu ban đầu (mã sinh viên), bắt đổi mật khẩu lần đầu, hộp thư (thư chào mừng, thư PL.01), trang tài khoản.
- **Trạng thái tác động lên đăng nhập:** Đang hoạt động / Chờ xóa → vào được (chờ xóa có cảnh báo PL.01); Bảo lưu → bị chặn (đã nhận PL.01 thì được vào lại để sao lưu); Đã xóa → "không tồn tại".
- Dữ liệu lưu riêng trong SQLite (`WEBMAIL_DB`), tách khỏi CSDL của website quản lý như hai hệ thống độc lập.
- Mật khẩu ban đầu là mã sinh viên (bắt đổi ở lần đăng nhập đầu; ai biết email và mã sinh viên đều đăng nhập được trước khi sinh viên đổi), website không lưu mật khẩu này; cán bộ vẫn tải được danh sách tài khoản của đợt để giao sinh viên;
  mật khẩu hết hiệu lực sau lần đổi đầu tiên.

Chạy riêng: `python -m webmail_sim` (cổng `WEBMAIL_PORT`, mặc định 8081). `chay-thu.bat`, `chay-docker.bat`, `chay-mysql.bat` đều tự bật webmail.
Đây là bản mô phỏng phục vụ đồ án, không dùng logo hay nhận diện chính thức của Trường hoặc Microsoft.

## Mở cho người khác truy cập qua Internet (Cloudflare Quick Tunnel)

Bật hệ thống trước (`chay-docker.bat` hoặc `chay-thu.bat`), rồi nhấp đúp **`chay-tren-may/mo-cong-khai.bat`**. Script mở hai tunnel `trycloudflare.com`
(không cần tài khoản Cloudflare) và in ra hai link HTTPS: website quản lý (8080) và webmail mô phỏng (8081). Nhấn Enter để tắt link.

- Cần cài `cloudflared`: `winget install Cloudflare.cloudflared`.
- Mỗi lần chạy link khác nhau; link chỉ sống khi cửa sổ còn mở và laptop còn bật. Quick Tunnel chỉ dành cho thử nghiệm, không cam kết ổn định.
- Script cảnh báo nếu tài khoản cán bộ còn mật khẩu mặc định `Passw0rd!`. Khi mở công khai chỉ dùng dữ liệu giả.

## Cấu trúc

```
docker/                     Dockerfile, docker-compose.yml, chay-docker.bat, lam-sach-docker.bat (xóa sạch dữ liệu)
chay-tren-may/              chay-thu.bat, chay-mysql.bat (không cần Docker), mo-cong-khai.bat (tạo link cho người khác vào)
samples/                    danh sách Excel và Quyết định mẫu (dữ liệu giả)
backend-python/eam/
  routes/ controllers/      Route -> Controller (không chứa nghiệp vụ)
  middleware/               xác thực phiên, nhận tệp tải lên, xử lý lỗi tập trung, kho phiên
  services/                 AuthService, ImportService, AccountService, NotificationService,
                            RevocationService, DeletionScheduler, WorkRecordService, DashboardService,
                            JobService/JobWorker
  repositories/             MySqlRepos (thật) và MemoryRepos (kiểm thử/demo) cùng hợp đồng
  integration/              IEmailSystemGateway: EmailSystemAdapter (thật) | MockEmailSystemAdapter;
                            IMailSender: SmtpMailSender | SchoolApiMailSender | MockMailSender; adapter_factory (EMAIL_MODE)
  server.py  worker.py      API (python -m eam.server) và worker (python -m eam.worker: hàng đợi job +
                            lập lịch xóa 01:00 hằng ngày giờ Việt Nam, chạy bù khi bỏ lỡ)
backend-python/scripts/     migrate, seed_admin, make_samples, dev_memory, backup, e2e_check, mo_cong_khai
backend-python/migrations/  001_schema.sql, 002_triggers.sql, 003–008 (bổ sung), down/, grants.sql
backend-python/tests/       pytest
frontend/src/pages/         Đăng nhập, Tổng quan, luồng 3 bước (Khởi tạo/Bảo lưu/Thu hồi), Thu hồi, Tài khoản, Hồ sơ
```

## API (tiền tố `/api/v1`)
`POST /auth/login|logout`, `GET /auth/me`; `POST /imports`, `GET /imports/{id}`, `POST /imports/{id}/confirm`, `GET /imports/{id}/credentials` (danh sách tài khoản kèm mật khẩu ban đầu, ghi nhật ký);
`GET /revocations[/{id}]`, `POST /revocations/{id}/notifications[/retry]`; `GET /jobs/{id}`;
`GET /accounts[/{id}]`; `GET /dashboard` (màn hình Tổng quan); `GET /metrics` (dạng Prometheus, cần đăng nhập); `GET /work-records[/{id}[/export|/decision]]`; `GET /templates/{CREATE|PRESERVE|REVOKE}`.
Lỗi trả dạng `{ "error": { "code": "E-…", "message": "…" } }` theo danh mục lỗi của báo cáo.

## Cấu hình
Xem `.env.example`. Hai chế độ email: `EMAIL_MODE=mock` (giả lập trong bộ nhớ, dùng cho kiểm thử) và `school` (gọi Admin API qua `SCHOOL_API_URL`; các cách chạy có sẵn trỏ tới webmail mô phỏng).

## Hạn chế đã biết
- **`EmailSystemAdapter` dựa trên API giả định** (PUT/POST/DELETE `/accounts/{email}`), do webmail mô phỏng cài đặt: khi nối hệ thống thật cần chuyển sang Microsoft Graph.
- Chỉ nhận `.xlsx` (đọc bằng openpyxl theo luồng); tệp `.xls` cũ bị từ chối kèm hướng dẫn lưu lại thành `.xlsx`.
- Phiên đăng nhập lưu trong bộ nhớ tiến trình (đủ cho một instance); khi chạy nhiều instance cần session store dùng chung (ví dụ Redis/MySQL).
- Hồ sơ chỉ đọc được bảo vệ bằng trigger và quyền: dùng tài khoản CSDL ứng dụng theo `migrations/grants.sql`, không dùng root khi vận hành thật.

## Vận hành
- **Giờ:** CSDL lưu thời điểm theo UTC; mọi ngày nghiệp vụ (ngày dự kiến xóa, hạn lưu, bộ lọc theo ngày, lịch 01:00) tính theo giờ Việt Nam.
- **Cán bộ:** website dùng một tài khoản cán bộ, tạo bằng `python -m scripts.seed_admin` (với `ADMIN_EMAIL`, `ADMIN_PASSWORD`); thêm `--reset` để đặt lại mật khẩu.
- **Worker:** mỗi thời điểm chỉ một worker chạy (khóa `GET_LOCK` của MySQL). Worker dừng đột ngột thì worker khởi động sau tự chạy tiếp tác vụ dang dở,
  không tạo trùng tài khoản. Trường hợp duy nhất có thể lặp: tắt đúng lúc vừa gửi xong một thư mà chưa kịp ghi kết quả thì thư đó được gửi lại.
- **Log JSON** có `ts, level, event, batchId, jobId, reason`; không ghi CCCD và mật khẩu.
- **Mã tương quan:** mỗi yêu cầu có `X-Request-Id` (nhận từ client hoặc tự sinh), được lưu vào `job.correlation_id`, nên log của API
  và worker cùng mang `correlationId` để lần theo một yêu cầu.
- **Metrics:** `GET /api/v1/metrics` trả `import_validate_seconds`, `jobs_total{type,status}`, `notices_total{result}`, `account_deletions_total`.
- **HTTPS:** đặt proxy HTTPS (nginx/Caddy) phía trước cổng 8080 và đặt `COOKIE_SECURE=true`.
