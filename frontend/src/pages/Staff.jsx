import React, { useEffect, useState } from 'react';
import { api } from '../api.js';
import { ErrorBox } from '../components.jsx';
/** Quản lý cán bộ, chỉ quản trị viên thấy. Không có nút xóa: cán bộ gắn với hồ sơ lưu 5 năm nên chỉ khóa. */
export default function Staff({ me }) {
  const [list, setList] = useState([]); const [err, setErr] = useState(null); const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState(''); const [fullName, setName] = useState(''); const [isAdmin, setAdmin] = useState(false);
  const [issued, setIssued] = useState(null); // mật khẩu tạm vừa cấp, chỉ hiện một lần
  const load = () => api.get('/staff').then(setList).catch(setErr);
  useEffect(() => { load(); }, []);
  async function run(call, after) {
    setErr(null); setIssued(null); setBusy(true);
    try { const out = await call(); if (out.temporaryPassword) setIssued(out); after && after(); await load(); } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  function add(e) {
    e.preventDefault();
    run(() => api.post('/staff', { email, fullName, isAdmin }), () => { setEmail(''); setName(''); setAdmin(false); });
  }
  const ask = (question, call) => { if (window.confirm(question)) run(call); };
  return (
    <section>
      <h1>Quản lý cán bộ</h1>
      <ErrorBox error={err} />
      {issued && <div className="alert info" role="status"><p>Mật khẩu tạm của <b>{issued.fullName}</b> ({issued.email}): <code className="secret">{issued.temporaryPassword}</code></p>
        <p>Mật khẩu chỉ hiện một lần này. Hãy gửi riêng cho cán bộ; họ phải đổi mật khẩu khi đăng nhập.</p>
        <button className="secondary" onClick={() => setIssued(null)}>Đã ghi lại, ẩn đi</button></div>}
      <form className="card" onSubmit={add} noValidate>
        <h2>Thêm cán bộ</h2>
        <div className="row"><label>Họ và tên<input value={fullName} onChange={(e) => setName(e.target.value)} /></label>
          <label>Email công vụ<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label></div>
        <label className="inline"><input type="checkbox" checked={isAdmin} onChange={(e) => setAdmin(e.target.checked)} /> Là quản trị viên (được quản lý cán bộ)</label>
        <div><button disabled={busy}>Thêm cán bộ</button></div>
      </form>
      <table><thead><tr><th>Họ và tên</th><th>Email</th><th>Quyền</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
        <tbody>{list.map((s) => <tr key={s.staffId}><td>{s.fullName}</td><td>{s.email}</td><td>{s.isAdmin ? 'Quản trị viên' : 'Cán bộ'}</td>
          <td><span className={s.isActive ? 'ok' : 'bad'}>{s.isActive ? 'Đang hoạt động' : 'Đã khóa'}</span>{s.mustChangePassword && ' · chưa đổi mật khẩu tạm'}</td>
          <td>{s.staffId === me.staffId ? <span className="muted">Tài khoản của bạn</span> : <>
            <button className="link" disabled={busy} onClick={() => ask(s.isActive ? `Khóa ${s.fullName}? Cán bộ sẽ bị đăng xuất ngay và không đăng nhập được.` : `Mở khóa ${s.fullName}?`, () => api.patch(`/staff/${s.staffId}`, { isActive: !s.isActive }))}>{s.isActive ? 'Khóa' : 'Mở khóa'}</button>{' · '}
            <button className="link" disabled={busy} onClick={() => ask(s.isAdmin ? `Bỏ quyền quản trị của ${s.fullName}?` : `Cấp quyền quản trị cho ${s.fullName}?`, () => api.patch(`/staff/${s.staffId}`, { isAdmin: !s.isAdmin }))}>{s.isAdmin ? 'Bỏ quyền quản trị' : 'Cấp quyền quản trị'}</button>{' · '}
            <button className="link" disabled={busy} onClick={() => ask(`Cấp lại mật khẩu cho ${s.fullName}? Mật khẩu cũ hết hiệu lực ngay.`, () => api.post(`/staff/${s.staffId}/reset-password`))}>Cấp lại mật khẩu</button></>}</td></tr>)}</tbody></table>
    </section>
  );
}
