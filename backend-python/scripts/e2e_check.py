"""Kiểm tra luồng đầy đủ qua API trên bản đang chạy (mặc định http://localhost:8080), kèm webmail mô phỏng (mặc định cổng 8081).
Chạy: python scripts/e2e_check.py [URL website quản lý] [URL webmail]"""
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.cookiejar import CookieJar

from openpyxl import Workbook, load_workbook

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8080'
BASE = ROOT + '/api/v1'
WEBMAIL = sys.argv[2] if len(sys.argv) > 2 else ROOT.replace(':8080', ':8081')
OK = FAIL = 0
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
anon = urllib.request.build_opener()


def call(method, path, body=None, files=None, form=None, opener=None, raw=False):
    headers, data = {}, None
    if files is not None or form is not None:
        b = uuid.uuid4().hex
        parts = []
        for k, v in (form or {}).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (fn, content, ct) in (files or {}).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\nContent-Type: {ct}\r\n\r\n'.encode() + content + b'\r\n')
        data = b''.join(parts) + f'--{b}--\r\n'.encode()
        headers['Content-Type'] = f'multipart/form-data; boundary={b}'
    elif body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        r = (opener or op).open(req)
        code, content = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, content = e.code, e.read()
    if raw:
        return code, content
    try:
        return code, json.loads(content or b'null')
    except ValueError:
        return code, content.decode('utf-8', 'replace')


def check(name, cond, detail=''):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(('  ĐẠT ' if cond else '  LỖI ') + name + ('' if cond else f'  -> {str(detail)[:300]}'))


def xlsx(headers, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


XL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'


def wait_job(job_id):
    for _ in range(60):
        c, j = call('GET', f'/jobs/{job_id}')
        if isinstance(j, dict) and j.get('status') in ('COMPLETED', 'FAILED', 'DONE', 'PARTIAL'):
            return j
        time.sleep(1)
    return j


def upload(type_, content, decision=False):
    files = {'file': (f'{type_}.xlsx', content, XL)}
    form = {'type': type_}
    if decision:
        files['decision'] = ('qd.pdf', PDF, 'application/pdf')
        form.update(decisionNo=f'QD-{uuid.uuid4().hex[:6]}', decisionDate='2026-12-01')
    return call('POST', '/imports', files=files, form=form)


print('1. Đăng nhập và phân quyền')
check('health', call('GET', '/health')[0] == 200)
check('chưa đăng nhập -> 401', call('GET', '/accounts', opener=anon)[0] == 401)
check('sai mật khẩu -> 401', call('POST', '/auth/login', {'email': 'canbo@daihocyhanoi.edu.vn', 'password': 'sai-mat-khau'}, opener=anon)[0] == 401)
c, me = call('POST', '/auth/login', {'email': 'canbo@daihocyhanoi.edu.vn', 'password': 'Passw0rd!'})
check('đăng nhập đúng', c == 200, me)
check('/auth/me', call('GET', '/auth/me')[0] == 200)

print('2. Tải mẫu')
for t in ('CREATE', 'PRESERVE', 'REVOKE'):
    c, b = call('GET', f'/templates/{t}', raw=True)
    check(f'mẫu {t}', c == 200 and b[:2] == b'PK', c)
check('loại mẫu sai -> 422', call('GET', '/templates/XYZ')[0] == 422)

print('3. Nhập danh sách khởi tạo (M.01) có lỗi')
tag = str(int(time.time()))[-6:]
H = ['Mã sinh viên', 'Họ và tên', 'CCCD', 'Niên khóa', 'Số điện thoại']
ids = [f'E2E{tag}{i}' for i in range(4)]
bad = xlsx(H, [[ids[0], 'Nguyễn Văn An', f'0010{tag}01', '2024', '0912345678'],
               [ids[1], 'Trần Thị Bình', '123', '2024', ''],
               [ids[1], 'Lê Văn Cường', f'0010{tag}03', '2024', ''],
               [ids[2], '', f'0010{tag}04', '2024', '']])
c, r = upload('CREATE', bad)
check('tải tệp lỗi lên -> 201', c == 201, r)
bid = r.get('batchId') if isinstance(r, dict) else None
c, p = call('GET', f'/imports/{bid}?onlyErrors=true')
codes = json.dumps(p, ensure_ascii=False)
check('phát hiện E-ROW (CCCD sai / thiếu họ tên)', 'E-ROW' in codes, p)
check('phát hiện E-DUP (trùng mã SV)', 'E-DUP' in codes, p)
c, r = call('POST', f'/imports/{bid}/confirm')
check('không cho xác nhận lô có lỗi', c >= 400, (c, r))
check('sai cột -> E-COLUMN', 'E-COLUMN' in json.dumps(upload('CREATE', xlsx(['Cột lạ', 'Khác'], [['a', 'b']]))[1]))

print('4. Nhập lô hợp lệ, xác nhận, chạy job')
good = xlsx(H, [[ids[i], f'Sinh Viên Thử {i}', f'0010{tag}1{i}', '2024', ''] for i in range(4)])
c, r = upload('CREATE', good)
bid = r.get('batchId') if isinstance(r, dict) else None
check('tải tệp hợp lệ', c == 201 and bid, r)
c, r = call('POST', f'/imports/{bid}/confirm')
check('xác nhận -> 202 + jobId', c == 202 and r.get('jobId'), (c, r))
j = wait_job(r.get('jobId'))
check('job khởi tạo hoàn tất', j.get('status') in ('COMPLETED', 'DONE'), j)
c, accs = call('GET', f'/accounts?q=E2E{tag}')
items = accs if isinstance(accs, list) else (accs.get('items') or accs.get('rows') or [])
emails = [a.get('emailAddress') for a in items]
check('tạo đủ 4 tài khoản ACTIVE', len(items) == 4 and all(a.get('status') == 'ACTIVE' for a in items), accs)
c, r = upload('CREATE', good)
check('nhập lại cùng SV -> E-EXISTS', 'E-EXISTS' in json.dumps(call('GET', f"/imports/{r.get('batchId')}")[1]), r)

print('5. Bảo lưu (M.02)')
c, r = upload('PRESERVE', xlsx(['Email'], [[emails[0]]]), decision=True)
c2, r2 = call('POST', f"/imports/{r.get('batchId')}/confirm")
if r2.get('jobId'):
    wait_job(r2['jobId'])
c, a = call('GET', f'/accounts?q={emails[0]}')
a = a if isinstance(a, list) else (a.get('items') or a.get('rows') or [])
check('tài khoản chuyển PRESERVED', a and a[0].get('status') == 'PRESERVED', (r, r2, a))
c, r = upload('PRESERVE', xlsx(['Email'], [[f'khongco{tag}@daihocyhanoi.edu.vn']]), decision=True)
check('email không tồn tại -> E-NOT-FOUND', 'E-NOT-FOUND' in json.dumps(call('GET', f"/imports/{r.get('batchId')}")[1]), r)

print('6. Thu hồi, gửi thông báo PL.01')
c, r = upload('REVOKE', xlsx(['Email'], [[e] for e in emails[1:4]]), decision=True)
rb = r.get('batchId')
c, r2 = call('POST', f'/imports/{rb}/confirm')
check('xác nhận lô thu hồi', c in (200, 202), (c, r2))
if r2.get('jobId'):
    wait_job(r2['jobId'])
c, r = call('POST', f'/revocations/{rb}/notifications')
check('yêu cầu gửi thông báo -> 202', c == 202, (c, r))
if isinstance(r, dict) and r.get('jobId'):
    j = wait_job(r['jobId'])
    check('job gửi thông báo hoàn tất', j.get('status') in ('COMPLETED', 'DONE'), j)
c, d = call('GET', f'/revocations/{rb}')
check('chi tiết lô thu hồi', c == 200, d)
c, a = call('GET', '/accounts?status=PENDING_DELETION')
a = a if isinstance(a, list) else (a.get('items') or a.get('rows') or [])
check('3 tài khoản chờ xóa', sum(1 for x in a if x.get('emailAddress') in emails[1:4]) == 3, a)
check('danh sách lô thu hồi', call('GET', '/revocations')[0] == 200)

print('7. Hồ sơ, tổng quan, giám sát')
c, recs = call('GET', '/work-records')
check('danh sách hồ sơ công việc', c == 200, recs)
ritems = recs if isinstance(recs, list) else (recs.get('items') or recs.get('rows') or [])
if ritems:
    rid = ritems[0].get('recordId') or ritems[0].get('id')
    check('xuất hồ sơ ra Excel', call('GET', f'/work-records/{rid}/export', raw=True)[1][:2] == b'PK')
c, dash = call('GET', '/dashboard')
check('tổng quan có số liệu', c == 200 and dash['accountsByStatus'].get('PENDING_DELETION', 0) >= 3, dash)
c, m = call('GET', '/metrics', raw=True)
check('/metrics', c == 200 and b'jobs_total' in m, m[:200])

print('7b. Cán bộ và mật khẩu')
c, st = call('POST', '/staff', {'email': f'e2e{tag}@daihocyhanoi.edu.vn', 'fullName': 'Cán bộ E2E'})
check('thêm cán bộ, nhận mật khẩu tạm', c == 201 and st.get('temporaryPassword'), st)
staff2 = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
call('POST', '/auth/login', {'email': st['email'], 'password': st['temporaryPassword']}, opener=staff2)
check('mật khẩu tạm: chưa đổi thì bị chặn', 'E-PASSWORD-CHANGE' in json.dumps(call('GET', '/accounts', opener=staff2)[1]))
c, r = call('POST', '/auth/change-password', {'currentPassword': st['temporaryPassword'], 'newPassword': 'MatKhau2026'}, opener=staff2)
check('đổi mật khẩu xong dùng được, nhưng không quản lý được cán bộ', c == 200 and call('GET', '/accounts', opener=staff2)[0] == 200
      and call('GET', '/staff', opener=staff2)[0] == 403, r)
call('PATCH', f"/staff/{st['staffId']}", {'isActive': False})
check('khóa cán bộ -> bị đăng xuất', call('GET', '/accounts', opener=staff2)[0] == 401)
check('hồ sơ có tên người xử lý', bool(ritems and ritems[0].get('confirmedByName')))

print('8. Webmail sinh viên mô phỏng')


def webmail(opener, path, form=None):
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    try:
        r = opener.open(urllib.request.Request(WEBMAIL + path, data=data))
        return r.geturl(), r.read().decode('utf-8', 'replace')
    except urllib.error.URLError as e:
        return None, str(e)


if webmail(anon, '/dang-nhap')[0] is None:
    print(f'  BỎ QUA (không kết nối được {WEBMAIL})')
else:
    c, b = call('GET', f'/imports/{bid}/credentials', raw=True)
    ws = load_workbook(io.BytesIO(b)).active if c == 200 else None
    cred = {row[4]: row[5] for row in ws.iter_rows(min_row=2, values_only=True) if row and row[4]} if ws else {}
    check('tải danh sách tài khoản kèm mật khẩu ban đầu', len(cred) == 4, (c, cred))
    if len(cred) == 4:
        sv = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        url, html = webmail(sv, '/dang-nhap', {'email': emails[1], 'password': 'Sai-mat-khau1'})
        check('sai mật khẩu -> báo lỗi', 'không đúng' in html, url)
        url, html = webmail(sv, '/dang-nhap', {'email': emails[1], 'password': cred[emails[1]]})
        check('đăng nhập lần đầu -> bắt đổi mật khẩu', url and url.endswith('/doi-mat-khau'), url)
        url, html = webmail(sv, '/doi-mat-khau', {'current': cred[emails[1]], 'new': 'MatKhau2025', 'again': 'MatKhau2025'})
        check('đổi mật khẩu -> vào hộp thư', url and '/hop-thu' in url, url)
        check('hộp thư có thư chào mừng và thư PL.01 (tài khoản chờ xóa vẫn vào được)', 'Chào mừng' in html and 'PL.01' in html, html[:200])
        url, html = webmail(urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())), '/dang-nhap',
                            {'email': emails[0], 'password': cred[emails[0]]})
        check('tài khoản bảo lưu bị chặn đăng nhập', 'bảo lưu' in html and url.endswith('/dang-nhap'), url)

print('9. Đăng xuất')
call('POST', '/auth/logout')
check('sau đăng xuất -> 401', call('GET', '/accounts')[0] == 401)

print(f'\nKết quả: {OK} đạt, {FAIL} lỗi')
sys.exit(1 if FAIL else 0)
