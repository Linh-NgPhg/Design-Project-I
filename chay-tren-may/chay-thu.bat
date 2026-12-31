@echo off
chcp 65001 >nul
rem Chay thu website (du lieu trong bo nho, khong can MySQL). Tu cai moi truong Python o lan chay dau.
cd /d "%~dp0..\backend-python"
if not exist ".venv\Scripts\python.exe" (
  echo Dang cai dat moi truong Python lan dau...
  python -m venv .venv || goto :err
  ".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || goto :err
)
echo Website quan ly : http://localhost:8080  -  dang nhap: canbo@daihocyhanoi.edu.vn / Passw0rd!
echo Webmail sinh vien (mo phong): http://localhost:8081  -  dang nhap bang email va mat khau lan dau la ma sinh vien
echo Nhan Ctrl+C de dung.
".venv\Scripts\python.exe" -m scripts.dev_memory
goto :eof
:err
echo Loi cai dat. Hay kiem tra Python 3.10+ da duoc cai va co trong PATH.
pause
