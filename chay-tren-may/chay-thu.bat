@echo off
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Dang cai dat moi truong Python lan dau...
  python -m venv .venv || goto :err
  ".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || goto :err
)
echo Nhan Ctrl+C de dung.
".venv\Scripts\python.exe" -m scripts.dev_memory
goto :eof
:err
echo Loi cai dat. Hay kiem tra Python 3.10+ da duoc cai va co trong PATH.
pause
