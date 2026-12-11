@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Lam sach du lieu ban Docker (xoa toan bo du lieu MySQL va tep da tai len) ===
choice /m "Ban chac chan muon xoa het du lieu"
if errorlevel 2 exit /b 0
docker compose down -v
echo.
echo Da xoa sach du lieu va dung he thong.
echo Muon chay lai: nhap dup chay-docker.bat
pause
