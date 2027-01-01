import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, STATUS_VI, ACTION_VI, RESULT_VI, fmt } from '../api.js';
import { ErrorBox } from '../components.jsx';
export default function Accounts() {
  const [params] = useSearchParams(); // /accounts?status=... từ màn hình Tổng quan
  const [q, setQ] = useState(''); const [status, setStatus] = useState(params.get('status') || ''); const [list, setList] = useState([]); const [sel, setSel] = useState(null); const [err, setErr] = useState(null);
  useEffect(() => { const t = setTimeout(() => api.get(`/accounts?q=${encodeURIComponent(q)}&status=${status}`).then((d) => { setList(d); setErr(null); }).catch(setErr), 250); return () => clearTimeout(t); }, [q, status]);
  return (
    <section>
      <h1>Tra cứu tài khoản</h1>
      <div className="row"><label>Mã SV, email hoặc họ tên<input value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <label>Trạng thái<select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Tất cả</option>{Object.entries(STATUS_VI).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label></div>
      <ErrorBox error={err} />
      <table><thead><tr><th>Email</th><th>Mã SV</th><th>Họ tên</th><th>Trạng thái</th><th>Ngày dự kiến xóa</th><th /></tr></thead>
        <tbody>{list.map((a) => <tr key={a.emailId}><td>{a.emailAddress}</td><td>{a.studentId}</td><td>{a.fullName}</td><td>{STATUS_VI[a.status]}</td><td>{a.scheduledDeletionDate ? a.scheduledDeletionDate.split('-').reverse().join('/') : '—'}</td>
          <td><button className="link" onClick={() => api.get(`/accounts/${a.emailId}`).then(setSel).catch(setErr)}>Lịch sử</button></td></tr>)}</tbody></table>
      {sel && <div className="card"><div className="card-head"><h2>Lịch sử xử lý – {sel.emailAddress}</h2><button className="secondary" onClick={() => setSel(null)} title="Đóng">Đóng ✕</button></div><ul>{sel.history.map((h) => <li key={h.detailId}>{fmt(h.actionAt)} · {ACTION_VI[h.action] || h.action} · <span className={h.result === 'FAILED' ? 'bad' : h.result === 'SUCCESS' ? 'ok' : ''}>{RESULT_VI[h.result] || h.result}</span>{h.note ? ` (${h.note})` : ''}</li>)}{!sel.history.length && <li>Chưa có.</li>}</ul></div>}
    </section>
  );
}
