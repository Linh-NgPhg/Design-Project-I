@echo off
chcp 65001 >nul
rem Mo website quan ly (8080) va webmail mo phong (8081) ra Internet bang Cloudflare Quick Tunnel (trycloudflare.com).
rem Can: he thong dang chay (chay-docker.bat hoac chay-thu.bat) va da cai cloudflared (winget install Cloudflare.cloudflared).
cd /d "%~dp0..\backend-python"
if not exist ".venv\Scripts\python.exe" (
  echo Chua co moi truong Python. Hay chay chay-thu.bat mot lan truoc.
  pause & exit /b 1
)
".venv\Scripts\python.exe" -m scripts.mo_cong_khai
pause