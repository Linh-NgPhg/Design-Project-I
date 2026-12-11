@echo off
chcp 65001 >nul
if not exist ".env" (
  pause & exit /b 1
)
for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do (
  for /f "tokens=1" %%v in ("%%b") do set "%%a=%%v"
)
set DB_HOST=localhost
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
start "EAM worker" ".venv\Scripts\python.exe" -m eam.worker
echo Nhan Ctrl+C de dung API (dong cua so "EAM worker" de dung worker).
".venv\Scripts\python.exe" -m eam.server
goto :eof
:err
echo Loi. Kiem tra MySQL dang chay, DB_PASSWORD trong .env dung va Python 3.10+ co trong PATH.
pause
