"""Mở website quản lý (8080) và webmail mô phỏng (8081) ra Internet bằng Cloudflare Quick Tunnel (trycloudflare.com).
Chạy: python -m scripts.mo_cong_khai   (hoặc nhấp đúp mo-cong-khai.bat). Hệ thống phải đang chạy trước.
Mỗi lần chạy Cloudflare cấp link ngẫu nhiên mới; đóng cửa sổ hoặc nhấn Enter là tắt link.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from eam.logger import ensure_utf8_stdout

SITES = [('Website quản lý (cán bộ)', 8080, '/api/v1/health'), ('Webmail sinh viên (mô phỏng)', 8081, '/dang-nhap')]
URL_RE = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com')
DEFAULT_ADMIN = {'email': 'canbo@daihocyhanoi.edu.vn', 'password': 'Passw0rd!'}


def find_cloudflared():
    for p in (shutil.which('cloudflared'), r'C:\Program Files (x86)\cloudflared\cloudflared.exe', r'C:\Program Files\cloudflared\cloudflared.exe'):
        if p and os.path.exists(p):
            return p
    return None


def is_up(port, path):
    try:
        with urllib.request.urlopen(f'http://localhost:{port}{path}', timeout=3) as r:
            return r.status < 500
    except Exception:
        return False


def default_password_works():
    req = urllib.request.Request('http://localhost:8080/api/v1/auth/login', data=json.dumps(DEFAULT_ADMIN).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status == 200
    except urllib.error.HTTPError:
        return False
    except Exception:
        return False


def start_tunnel(exe, port, found):
    proc = subprocess.Popen([exe, 'tunnel', '--no-autoupdate', '--url', f'http://localhost:{port}'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')

    def read():
        for line in proc.stderr:
            m = URL_RE.search(line)
            if m and port not in found:
                found[port] = m.group(0)
    threading.Thread(target=read, daemon=True).start()
    return proc


def preflight():
    """Kiểm tra trước khi mở: có cloudflared, hệ thống đang chạy, cảnh báo mật khẩu mặc định. Trả đường dẫn cloudflared hoặc None."""
    exe = find_cloudflared()
    if not exe:
        sys.exit('Chưa cài cloudflared. Cài bằng: winget install Cloudflare.cloudflared')
    down = [name for name, port, path in SITES if not is_up(port, path)]
    if down:
        sys.exit('Hệ thống chưa chạy: ' + ', '.join(down) + '.\nHãy bật bằng chay-docker.bat hoặc chay-thu.bat trước, rồi chạy lại file này.')
    if default_password_works():
        print('CẢNH BÁO: tài khoản cán bộ vẫn dùng mật khẩu mặc định Passw0rd! (ghi công khai trong README).')
        print('Ai có link đều có thể đăng nhập trang cán bộ. Chỉ dùng dữ liệu giả khi mở công khai.')
        if input('Vẫn mở công khai? (c = có, k = không): ').strip().lower() not in ('c', 'co', 'có', 'y', 'yes'):
            return None
    return exe


def dns_ready(urls, timeout=45):
    """Link trycloudflare có khi đã cấp nhưng DNS bên Cloudflare chưa có (trình duyệt báo "This site can't be reached")."""
    hosts = {u.split('//', 1)[1] for u in urls}
    deadline = time.time() + timeout
    while hosts and time.time() < deadline:
        for h in list(hosts):
            try:
                socket.gethostbyname(h)
                hosts.discard(h)
            except OSError:
                pass
        if hosts:
            time.sleep(3)
    return not hosts


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 80))      # UDP: không gửi gói nào, chỉ để biết IP mạng nội bộ
            return s.getsockname()[0]
    except OSError:
        return None


def warn_dns():
    print('\nCẢNH BÁO: Cloudflare đã cấp link nhưng tên miền chưa phân giải được (lỗi phía Cloudflare, không phải máy bạn).')
    print('Thử: đợi thêm 1–2 phút rồi tải lại; hoặc nhấn Enter tắt và chạy lại để lấy link mới.')
    ip = lan_ip()
    if ip:
        print(f'Người cùng mạng Wi-Fi/LAN có thể vào trực tiếp: http://{ip}:8080 và http://{ip}:8081')
        print('(Lần đầu Windows có thể hỏi cho phép tường lửa – chọn Allow.)')


def main():
    ensure_utf8_stdout()
    exe = preflight()
    if not exe:
        return
    found, procs = {}, []
    print('Đang mở tunnel qua Cloudflare (khoảng 5–20 giây)...')
    try:
        for _, port, _ in SITES:
            procs.append(start_tunnel(exe, port, found))
        deadline = time.time() + 60
        while len(found) < len(SITES) and time.time() < deadline and all(p.poll() is None for p in procs):
            time.sleep(0.5)
        if len(found) < len(SITES):
            sys.exit('Không lấy được link từ Cloudflare. Kiểm tra kết nối Internet rồi thử lại.')
        print('\n' + '=' * 70)
        for name, port, _ in SITES:
            print(f'  {name:32s} {found[port]}')
        print('=' * 70)
        print('Gửi link cho người khác. Webmail: đăng nhập bằng email được cấp, mật khẩu lần đầu là mã sinh viên.')
        print('Link chỉ sống khi cửa sổ này mở. Link mới có thể mất 10–30 giây mới vào được.')
        print('Đang kiểm tra tên miền đã sẵn sàng chưa...')
        if dns_ready(found.values()):
            print('Link đã sẵn sàng.')
        else:
            warn_dns()
        input('\nNhấn Enter để TẮT link công khai...')
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()
        print('Đã tắt link công khai.')


if __name__ == '__main__':
    main()
