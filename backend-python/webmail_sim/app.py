"""
Webmail sinh viên MÔ PHỎNG: đóng vai hệ thống email của Trường (thực tế là Microsoft 365) để chạy thử đầu cuối.
 - Admin API (/admin-api, Bearer token): website quản lý gọi để tạo / bảo lưu / xóa tài khoản và gửi thư (PL.01).
 - Giao diện sinh viên: đăng nhập bằng email được cấp, đổi mật khẩu lần đầu, đọc thư, xem tài khoản.
Không phải dịch vụ thật của Trường; không dùng logo hay nhận diện chính thức.
"""
import hmac
import re
import secrets
from datetime import datetime, timedelta

import bcrypt
from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from jinja2 import DictLoader

from .store import MailStore

DOMAIN = '@daihocyhanoi.edu.vn'
WELCOME_SENDER = 'Phòng CNTT&TT <no-reply@daihocyhanoi.edu.vn>'
STATE_VI = {'ACTIVE': 'Đang hoạt động', 'PRESERVED': 'Đang bảo lưu'}


def _hash(pw):
    return bcrypt.hashpw(pw.encode('utf-8'), bcrypt.gensalt(rounds=10)).decode('ascii')


def _check(pw, h):
    try:
        return bcrypt.checkpw(pw.encode('utf-8'), h.encode('ascii'))
    except ValueError:
        return False


def _vn_time(iso):
    """'2026-12-29T03:05:00Z' -> '10:05 29/12/2026' (giờ Việt Nam)."""
    try:
        t = datetime.strptime(iso, '%Y-%m-%dT%H:%M:%SZ') + timedelta(hours=7)
        return t.strftime('%H:%M %d/%m/%Y')
    except (TypeError, ValueError):
        return iso or ''


def password_problem(pw, old_hash):
    if len(pw) < 8:
        return 'Mật khẩu mới phải có ít nhất 8 ký tự.'
    if not (re.search('[a-z]', pw) and re.search('[A-Z]', pw) and re.search('[0-9]', pw)):
        return 'Mật khẩu mới phải có chữ hoa, chữ thường và chữ số.'
    if _check(pw, old_hash):
        return 'Mật khẩu mới phải khác mật khẩu hiện tại.'
    return None


def create_app(store: MailStore, api_token: str, secret_key: str | None = None):  # noqa: C901  (hàm dựng: mỗi route là một hàm con ngắn)
    app = Flask(__name__)
    app.secret_key = secret_key or secrets.token_hex(16)
    app.config.update(SESSION_COOKIE_NAME='webmail_session', SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_HTTPONLY=True)
    app.jinja_loader = DictLoader(TEMPLATES)
    app.jinja_env.filters['vntime'] = _vn_time

    # ------------------------------------------------------------------ Admin API (cho website quản lý)
    def require_token():
        auth = request.headers.get('Authorization', '')
        if not hmac.compare_digest(auth, f'Bearer {api_token}'):
            abort(401)

    def norm(email):
        return email.strip().lower()

    @app.put('/admin-api/accounts/<path:email>')
    def api_create(email):
        require_token()
        email = norm(email)
        if not email.endswith(DOMAIN):
            return jsonify({'error': 'domain'}), 422
        body = request.get_json(silent=True) or {}
        user = store.get_user(email)
        if user and user['student_id'] != body.get('studentId'):
            return jsonify({'error': 'address_taken'}), 409  # địa chỉ thuộc người khác
        if user:
            # Lũy đẳng: gọi lại cho sinh viên CHƯA đăng nhập lần nào thì nhận mật khẩu ban đầu mới nhất (worker gửi lại sau khi bị dừng giữa chừng);
            # sinh viên đã tự đổi mật khẩu thì giữ nguyên.
            if body.get('initialPassword') and user['must_change_password']:
                store.set_initial_password(email, _hash(body['initialPassword']))
            return jsonify({'email': email, 'created': False}), 200
        password = body.get('initialPassword') or secrets.token_urlsafe(9)
        store.create_user(email, body.get('fullName') or email, body.get('studentId'), _hash(password), bool(body.get('forceChangePassword', True)))
        store.add_message(email, WELCOME_SENDER, 'Chào mừng bạn đến với hệ thống email của Trường',
                          f'Chào {body.get("fullName") or "bạn"},\n\nTài khoản email {email} của bạn đã được khởi tạo.\n'
                          'Ở lần đăng nhập đầu tiên, bạn cần đổi mật khẩu ban đầu (mã sinh viên) sang mật khẩu riêng.\n\n'
                          'Hỗ trợ kỹ thuật: Phòng CNTT&TT.\n\nPhòng Công nghệ thông tin và Truyền thông')
        return jsonify({'email': email, 'created': True}), 201

    @app.get('/admin-api/accounts/<path:email>')
    def api_get(email):
        require_token()
        u = store.get_user(norm(email))
        if not u:
            return jsonify({'error': 'not_found'}), 404
        return jsonify({'email': u['email'], 'fullName': u['full_name'], 'state': u['state']}), 200

    @app.post('/admin-api/accounts/<path:email>/preserve')
    def api_preserve(email):
        require_token()
        store.set_state(norm(email), 'PRESERVED')
        return '', 204

    @app.delete('/admin-api/accounts/<path:email>')
    def api_delete(email):
        require_token()
        return ('', 204) if store.delete_user(norm(email)) else (jsonify({'error': 'not_found'}), 404)

    @app.post('/admin-api/messages')
    def api_send():
        require_token()
        body = request.get_json(silent=True) or {}
        to = norm(body.get('to') or '')
        if not store.get_user(to):
            return jsonify({'error': 'recipient_not_found'}), 404
        mid = store.add_message(to, body.get('from') or 'no-reply@daihocyhanoi.edu.vn', body.get('subject') or '(không tiêu đề)', body.get('text') or '')
        return jsonify({'messageId': mid}), 202

    # ------------------------------------------------------------------ Giao diện sinh viên
    def has_notice(u):
        return any('PL.01' in m['subject'] for m in store.list_messages(u['email']))

    def blocked(u):
        """Tài khoản bảo lưu bị chặn; đã nhận PL.01 thì được vào lại để đọc thông báo và sao lưu trước khi bị xóa."""
        return u['state'] == 'PRESERVED' and not has_notice(u)

    def current_user():
        email = session.get('email')
        u = store.get_user(email) if email else None
        if not u or blocked(u):  # tài khoản bị bảo lưu / xóa trong lúc đang đăng nhập
            session.clear()
            return None
        return u

    @app.get('/')
    def home():
        return redirect(url_for('inbox'))

    @app.route('/dang-nhap', methods=['GET', 'POST'])
    def login():
        error = None
        email = ''
        if request.method == 'POST':
            email = norm(request.form.get('email', ''))
            pw = request.form.get('password', '')
            u = store.get_user(email)
            if not email or not pw:
                error = 'Vui lòng nhập email và mật khẩu.'
            elif not u:
                error = 'Tài khoản không tồn tại hoặc đã bị thu hồi. Liên hệ Phòng CNTT&TT nếu bạn cho rằng đây là nhầm lẫn.'
            elif not _check(pw, u['password_hash']):
                error = 'Email hoặc mật khẩu không đúng.'
            elif blocked(u):
                error = 'Tài khoản đang được bảo lưu theo Quyết định của Nhà trường nên tạm thời không đăng nhập được.'
            else:
                session.clear()
                session['email'] = email
                store.touch_login(email)
                return redirect(url_for('change_password' if u['must_change_password'] else 'inbox'))
        return render_template('login.html', error=error, email=email)

    @app.post('/dang-xuat')
    def logout():
        session.clear()
        return redirect(url_for('login'))

    @app.route('/doi-mat-khau', methods=['GET', 'POST'])
    def change_password():
        u = current_user()
        if not u:
            return redirect(url_for('login'))
        error = None
        if request.method == 'POST':
            cur, new, again = (request.form.get(k, '') for k in ('current', 'new', 'again'))
            if not _check(cur, u['password_hash']):
                error = 'Mật khẩu hiện tại không đúng.'
            elif new != again:
                error = 'Hai lần nhập mật khẩu mới không khớp.'
            else:
                error = password_problem(new, u['password_hash'])
            if not error:
                store.set_password(u['email'], _hash(new))
                return redirect(url_for('inbox', ok='1'))
        return render_template('password.html', user=u, error=error, first=bool(u['must_change_password']))

    @app.get('/hop-thu')
    def inbox():
        u = current_user()
        if not u:
            return redirect(url_for('login'))
        if u['must_change_password']:
            return redirect(url_for('change_password'))
        messages = store.list_messages(u['email'])
        selected = None
        mid = request.args.get('id', type=int)
        if mid:
            selected = store.get_message(u['email'], mid)
            if selected and not selected['is_read']:
                store.mark_read(mid)
                selected['is_read'] = 1
                for m in messages:
                    if m['message_id'] == mid:
                        m['is_read'] = 1
        elif messages:
            return redirect(url_for('inbox', id=messages[0]['message_id']))
        revoked = any('PL.01' in m['subject'] for m in messages)
        return render_template('inbox.html', user=u, messages=messages, selected=selected, revoked=revoked,
                               unread=sum(1 for m in messages if not m['is_read']), ok=request.args.get('ok'))

    @app.get('/tai-khoan')
    def account():
        u = current_user()
        if not u:
            return redirect(url_for('login'))
        revoked = has_notice(u)
        return render_template('account.html', user=u, state='Chờ xóa' if revoked else STATE_VI.get(u['state'], u['state']), revoked=revoked)

    return app


TEMPLATES = {
    'base.html': """<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{% block title %}Webmail sinh viên{% endblock %} – mô phỏng</title>
<style>
:root { --red:#AB0101; --red2:#890C25; --red3:#B71A34; --ink:#262626; --muted:#737477; --bg:#f6f6f6; --line:#e2e2e2; }
* { box-sizing:border-box; }
body { margin:0; font-family:"Roboto","Segoe UI",Arial,sans-serif; color:var(--ink); background:var(--bg); font-size:15px; }
a { color:var(--red2); }
.top { background:linear-gradient(90deg,var(--red2),var(--red3)); color:#fff; padding:0 24px; height:60px; display:flex; align-items:center; gap:24px; }
.brand { font-weight:700; font-size:18px; letter-spacing:.2px; }
.brand small { display:block; font-weight:400; font-size:12px; opacity:.85; }
.nav { display:flex; gap:4px; margin-left:auto; align-items:center; }
.nav a, .nav button { color:#fff; text-decoration:none; padding:8px 14px; border-radius:6px; background:none; border:0; font:inherit; cursor:pointer; }
.nav a.on, .nav a:hover, .nav button:hover { background:rgba(255,255,255,.16); }
.who { font-size:13px; opacity:.9; margin-right:8px; }
.sim { background:#fff4e5; color:#8a5300; text-align:center; font-size:12.5px; padding:5px; border-bottom:1px solid #f1d8b0; }
main { max-width:1180px; margin:20px auto; padding:0 20px; }
.card { background:#fff; border:1px solid var(--line); border-radius:10px; padding:22px 26px; }
h1 { font-size:22px; margin:0 0 14px; } h2 { font-size:18px; margin:0 0 10px; }
label { display:block; margin:12px 0 4px; font-size:14px; color:#444; }
input[type=email], input[type=password], input[type=text] { width:100%; padding:10px 12px; border:1px solid #cfcfcf; border-radius:6px; font:inherit; }
input:focus { outline:2px solid #e9b3bb; border-color:var(--red3); }
.btn { background:var(--red); color:#fff; border:0; border-radius:6px; padding:10px 20px; font:inherit; font-weight:500; cursor:pointer; margin-top:16px; }
.btn:hover { background:var(--red2); }
.alert { border-radius:6px; padding:10px 14px; margin:10px 0; font-size:14px; }
.alert.err { background:#fdecea; color:#8c1d18; border:1px solid #f5c2bd; }
.alert.ok { background:#eaf6ef; color:#1b6e3a; border:1px solid #bfe3cc; }
.alert.warn { background:#fff4e5; color:#7a4a00; border:1px solid #f1d8b0; }
.muted { color:var(--muted); font-size:13.5px; }
footer { text-align:center; color:var(--muted); font-size:12.5px; padding:24px; }
.login-wrap { max-width:420px; margin:60px auto; }
.mail { display:grid; grid-template-columns:340px 1fr; gap:16px; min-height:520px; }
.list { background:#fff; border:1px solid var(--line); border-radius:10px; overflow:hidden; }
.list h2 { padding:14px 16px; margin:0; border-bottom:1px solid var(--line); font-size:16px; }
.item { display:block; padding:12px 16px; border-bottom:1px solid #f0f0f0; text-decoration:none; color:var(--ink); border-left:3px solid transparent; }
.item:hover { background:#fafafa; } .item.on { background:#fbeef0; border-left-color:var(--red3); }
.item .from { font-size:13px; color:var(--muted); display:flex; justify-content:space-between; gap:8px; }
.item .subj { margin-top:3px; font-size:14.5px; }
.item.unread .subj { font-weight:700; } .item.unread .from { color:var(--ink); }
.read { background:#fff; border:1px solid var(--line); border-radius:10px; padding:22px 26px; }
.read .meta { color:var(--muted); font-size:13.5px; border-bottom:1px solid var(--line); padding-bottom:12px; margin-bottom:16px; }
.read pre { white-space:pre-wrap; font-family:inherit; font-size:15px; line-height:1.65; margin:0; }
table.info { border-collapse:collapse; } table.info td { padding:8px 18px 8px 0; } table.info td:first-child { color:var(--muted); }
.badge { display:inline-block; padding:2px 10px; border-radius:12px; font-size:13px; background:#eaf6ef; color:#1b6e3a; }
@media (max-width:800px) { .mail { grid-template-columns:1fr; } .top { height:auto; flex-wrap:wrap; padding:10px 16px; } }
</style></head><body>
<header class="top">
  <div class="brand">Webmail sinh viên<small>Trường Đại học Y Hà Nội · bản mô phỏng</small></div>
  {% if user %}<nav class="nav"><span class="who">{{ user.email }}</span>
    <a href="{{ url_for('inbox') }}" class="{{ 'on' if active == 'inbox' }}">Hộp thư</a>
    <a href="{{ url_for('account') }}" class="{{ 'on' if active == 'account' }}">Tài khoản</a>
    <form method="post" action="{{ url_for('logout') }}" style="margin:0"><button>Đăng xuất</button></form></nav>{% endif %}
</header>
<div class="sim">Hệ thống mô phỏng phục vụ đồ án – không phải dịch vụ email thật của Trường. Thực tế Trường dùng Microsoft 365.</div>
<main>{% block body %}{% endblock %}</main>
<footer>Hỗ trợ kỹ thuật: Phòng Công nghệ thông tin và Truyền thông (mô phỏng)</footer>
</body></html>""",

    'login.html': """{% extends 'base.html' %}{% block title %}Đăng nhập{% endblock %}{% block body %}
<div class="login-wrap card">
  <h1>Đăng nhập email sinh viên</h1>
  <p class="muted">Dùng địa chỉ email @daihocyhanoi.edu.vn và mật khẩu. Lần đăng nhập đầu tiên, mật khẩu là <b>mã sinh viên</b> của bạn.</p>
  {% if error %}<div class="alert err">{{ error }}</div>{% endif %}
  <form method="post" novalidate>
    <label for="email">Email</label><input id="email" type="email" name="email" value="{{ email }}" placeholder="ten.hd24@daihocyhanoi.edu.vn" autofocus>
    <label for="pw">Mật khẩu</label><input id="pw" type="password" name="password">
    <button class="btn">Đăng nhập</button>
  </form>
</div>{% endblock %}""",

    'password.html': """{% extends 'base.html' %}{% set active = 'account' %}{% block title %}Đổi mật khẩu{% endblock %}{% block body %}
<div class="login-wrap card">
  <h1>Đổi mật khẩu</h1>
  {% if first %}<div class="alert warn">Đây là lần đăng nhập đầu tiên. Bạn cần đổi mật khẩu ban đầu (mã sinh viên) trước khi sử dụng email.</div>{% endif %}
  {% if error %}<div class="alert err">{{ error }}</div>{% endif %}
  <form method="post" novalidate>
    <label for="c">Mật khẩu hiện tại</label><input id="c" type="password" name="current" autofocus>
    <label for="n">Mật khẩu mới</label><input id="n" type="password" name="new">
    <label for="a">Nhập lại mật khẩu mới</label><input id="a" type="password" name="again">
    <p class="muted">Ít nhất 8 ký tự, gồm chữ hoa, chữ thường và chữ số.</p>
    <button class="btn">Đổi mật khẩu</button>
  </form>
</div>{% endblock %}""",

    'inbox.html': """{% extends 'base.html' %}{% set active = 'inbox' %}{% block title %}Hộp thư{% endblock %}{% block body %}
{% if ok %}<div class="alert ok">Đổi mật khẩu thành công.</div>{% endif %}
{% if revoked %}<div class="alert warn">Tài khoản của bạn đã có thông báo thu hồi (PL.01). Hãy sao lưu dữ liệu trước ngày xóa ghi trong thư.</div>{% endif %}
<div class="mail">
  <div class="list"><h2>Hộp thư đến{% if unread %} ({{ unread }} chưa đọc){% endif %}</h2>
    {% for m in messages %}<a class="item {{ 'on' if selected and selected.message_id == m.message_id }} {{ 'unread' if not m.is_read }}" href="{{ url_for('inbox', id=m.message_id) }}">
      <div class="from"><span>{{ m.sender }}</span><span>{{ m.sent_at | vntime }}</span></div><div class="subj">{{ m.subject }}</div></a>
    {% else %}<p class="muted" style="padding:16px">Chưa có thư nào.</p>{% endfor %}
  </div>
  <div class="read">{% if selected %}
    <h2>{{ selected.subject }}</h2>
    <div class="meta">Từ: {{ selected.sender }}<br>Đến: {{ user.email }}<br>Lúc: {{ selected.sent_at | vntime }}</div>
    <pre>{{ selected.body }}</pre>
  {% else %}<p class="muted">Chọn một thư để đọc.</p>{% endif %}</div>
</div>{% endblock %}""",

    'account.html': """{% extends 'base.html' %}{% set active = 'account' %}{% block title %}Tài khoản{% endblock %}{% block body %}
<div class="card" style="max-width:640px">
  <h1>Thông tin tài khoản</h1>
  {% if revoked %}<div class="alert warn">Tài khoản đã có thông báo thu hồi (PL.01) và sẽ bị xóa vào ngày ghi trong thư. Hãy sao lưu dữ liệu.</div>{% endif %}
  <table class="info">
    <tr><td>Email</td><td><b>{{ user.email }}</b></td></tr>
    <tr><td>Họ và tên</td><td>{{ user.full_name }}</td></tr>
    <tr><td>Mã sinh viên</td><td>{{ user.student_id or '—' }}</td></tr>
    <tr><td>Trạng thái</td><td><span class="badge">{{ state }}</span></td></tr>
    <tr><td>Ngày khởi tạo</td><td>{{ user.created_at | vntime }}</td></tr>
    <tr><td>Lần đăng nhập gần nhất</td><td>{{ user.last_login_at | vntime }}</td></tr>
  </table>
  <p><a href="{{ url_for('change_password') }}">Đổi mật khẩu</a></p>
</div>{% endblock %}""",
}
