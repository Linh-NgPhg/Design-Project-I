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

if not exist "..\.env" (
  copy "..\.env.example" "..\.env" >nul
  echo Da tao file .env tu .env.example
)

echo Dang build va khoi dong (lan dau mat vai phut)...
docker compose --env-file ..\.env up -d --build
if errorlevel 1 (
  echo [LOI] Khoi dong that bai. Xem log: docker compose -p eam logs
  pause
  exit /b 1
)

echo Dang doi server san sang...
for /l %%i in (1,1,60) do (
  curl -s -o nul http://localhost:8080/ && goto ready
  timeout /t 2 >nul
)
echo [CANH BAO] Server chua phan hoi. Xem log: docker compose -p eam logs api
pause
exit /b 1

:ready
echo.
echo Website quan ly : http://localhost:8080
echo Webmail sinh vien (mo phong): http://localhost:8081
echo Dang nhap: canbo@daihocyhanoi.edu.vn / Passw0rd!
echo Tat he thong: docker compose -p eam down    (them -v de xoa ca du lieu MySQL)
start http://localhost:8080
pause
