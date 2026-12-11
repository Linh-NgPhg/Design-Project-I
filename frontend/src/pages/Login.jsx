import React, { useState } from 'react';
import { api } from '../api.js';
import { ErrorBox } from '../components.jsx';
export default function Login({ onLogin }) {
  const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [err, setErr] = useState(null); const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault(); setErr(null);
    const missing = !email.trim() ? 'Vui lòng nhập email công vụ.' : !/^\S+@\S+\.\S+$/.test(email.trim()) ? 'Email không đúng định dạng (ví dụ: canbo@daihocyhanoi.edu.vn).' : !password ? 'Vui lòng nhập mật khẩu.' : null;
    if (missing) { setErr({ message: missing }); return; }
    setBusy(true);
    try { onLogin(await api.post('/auth/login', { email, password })); } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  return (
    <form className="card login" onSubmit={submit} noValidate>
      <h1>Đăng nhập</h1>
      <p className="muted">Website quản lý tài khoản email sinh viên – Phòng CNTT&amp;TT</p>
      <ErrorBox error={err} />
      <label>Email công vụ<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus /></label>
      <label>Mật khẩu<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
      <button disabled={busy}>{busy ? 'Đang đăng nhập…' : 'Đăng nhập'}</button>
    </form>
  );
}
