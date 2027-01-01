@echo off
chcp 65001 >nul
rem Chay day du voi MySQL that: migrate, tao can bo, worker (cua so rieng), API.
rem Can: MySQL Server 8 dang chay, tep .env (sao chep tu .env.example, dien DB_PASSWORD la mat khau root MySQL, khong chua dau cach).
cd /d "%~dp0.."
if not exist ".env" (
  echo Chua co tep .env. Hay chay: copy .env.example .env o thu muc goc cua project, roi sua DB_PASSWORD.
  pause & exit /b 1
)
for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do (
  for /f "tokens=1" %%v in ("%%b") do set "%%a=%%v"
)
rem Dung 127.0.0.1: tren Windows, "localhost" thu IPv6 truoc nen moi lan goi cham khoang 2 giay.
set DB_HOST=127.0.0.1
set EMAIL_MODE=school
set SCHOOL_API_URL=http://127.0.0.1:8081/admin-api
if not defined SCHOOL_API_TOKEN set SCHOOL_API_TOKEN=dev-school-token
if not defined ADMIN_EMAIL set ADMIN_EMAIL=canbo@daihocyhanoi.edu.vn
if not defined ADMIN_PASSWORD set ADMIN_PASSWORD=Passw0rd!
cd backend-python
if not exist ".venv\Scripts\python.exe" (
  echo Dang cai dat moi truong Python lan dau...
  python -m venv .venv || goto :err
  ".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || goto :err
)
".venv\Scripts\python.exe" -m scripts.migrate || goto :err
".venv\Scripts\python.exe" -m scripts.seed_admin || goto :err
start "EAM webmail" ".venv\Scripts\python.exe" -m webmail_sim
start "EAM worker" ".venv\Scripts\python.exe" -m eam.worker
echo Website quan ly : http://localhost:8080  -  dang nhap: %ADMIN_EMAIL% / %ADMIN_PASSWORD%
echo Webmail sinh vien (mo phong): http://localhost:8081
echo Nhan Ctrl+C de dung API (dong cua so "EAM worker" va "EAM webmail" de dung hai phan con lai).
".venv\Scripts\python.exe" -m eam.server
goto :eof
:err
echo Loi. Kiem tra MySQL dang chay, DB_PASSWORD trong .env dung va Python 3.10+ co trong PATH.
pause
