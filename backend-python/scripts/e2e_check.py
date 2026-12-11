import io
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from http.cookiejar import CookieJar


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

call('POST', '/auth/logout')
check('sau đăng xuất -> 401', call('GET', '/accounts')[0] == 401)

print(f'\nKết quả: {OK} đạt, {FAIL} lỗi')
sys.exit(1 if FAIL else 0)
