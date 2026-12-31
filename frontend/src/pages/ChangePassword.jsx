import React, { useState } from 'react';
import { api } from '../api.js';
import { ErrorBox } from '../components.jsx';
/** Đổi mật khẩu của cán bộ đang đăng nhập. forced: đang dùng mật khẩu tạm, phải đổi mới vào được các trang khác. */
export default function ChangePassword({ forced, onChanged, onLogout }) {
  const [cur, setCur] = useState(''); const [pw, setPw] = useState(''); const [again, setAgain] = useState('');
  const [err, setErr] = useState(null); const [ok, setOk] = useState(false); const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault(); setErr(null); setOk(false);
    const missing = !cur ? 'Vui lòng nhập mật khẩu hiện tại.' : !pw ? 'Vui lòng nhập mật khẩu mới.' : pw !== again ? 'Hai lần nhập mật khẩu mới không giống nhau.' : null;
    if (missing) { setErr({ message: missing }); return; }
    setBusy(true);
    try {
      const staff = await api.post('/auth/change-password', { currentPassword: cur, newPassword: pw });
      setCur(''); setPw(''); setAgain(''); setOk(true); onChanged(staff);
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  const field = (label, value, set, auto) => <label>{label}<input type="password" autoComplete={auto} value={value} onChange={(e) => set(e.target.value)} /></label>;
  return (
    <form className="card login" onSubmit={submit} noValidate>
      <h1>Đổi mật khẩu</h1>
      {forced && <div className="alert warn">Bạn đang dùng mật khẩu tạm. Hãy đặt mật khẩu mới để tiếp tục.</div>}
      <ErrorBox error={err} />
      {ok && <div className="alert success" role="status">Đã đổi mật khẩu. Các thiết bị khác đã được đăng xuất.</div>}
      {field(forced ? 'Mật khẩu tạm' : 'Mật khẩu hiện tại', cur, setCur, 'current-password')}
      {field('Mật khẩu mới', pw, setPw, 'new-password')}
      {field('Nhập lại mật khẩu mới', again, setAgain, 'new-password')}
      <p className="muted">Ít nhất 8 ký tự, có chữ hoa, chữ thường và chữ số.</p>
      <button disabled={busy}>{busy ? 'Đang lưu…' : 'Đổi mật khẩu'}</button>{' '}
      {forced && <button type="button" className="secondary" onClick={onLogout}>Đăng xuất</button>}
    </form>
  );
}
