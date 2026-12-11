@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Chay day du bang Docker (api + worker + MySQL) ===

docker info >nul 2>&1
if errorlevel 1 (
  echo [LOI] Docker chua chay. Hay mo Docker Desktop, doi bao "Engine running" roi chay lai file nay.
  pause
  exit /b 1
)

  echo Da tao file .env tu .env.example
)

echo Dang build va khoi dong (lan dau mat vai phut)...
if errorlevel 1 (
  pause
  exit /b 1
)

echo Dang doi server san sang...
for /l %%i in (1,1,60) do (
  curl -s -o nul http://localhost:8080/ && goto ready
  timeout /t 2 >nul
)
pause
exit /b 1

:ready
echo.
echo Dang nhap: canbo@daihocyhanoi.edu.vn / Passw0rd!
start http://localhost:8080
pause
