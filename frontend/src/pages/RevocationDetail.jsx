import React, { useEffect, useState, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import { api, BATCH_VI, NOTICE_VI, STATUS_VI } from '../api.js';
import { ErrorBox, JobProgress } from '../components.jsx';
export default function RevocationDetail() {
  const { batchId } = useParams();
  const [d, setD] = useState(null); const [err, setErr] = useState(null); const [jobId, setJobId] = useState(null); const [running, setRunning] = useState(false);
  const load = useCallback(() => api.get(`/revocations/${batchId}`).then(setD).catch(setErr), [batchId]);
  useEffect(() => { load(); }, [load]);
  async function act(path) { setErr(null); try { setJobId((await api.post(`/revocations/${batchId}/${path}`)).jobId); setRunning(true); } catch (x) { setErr(x); } }
  if (!d) return <section><ErrorBox error={err} /><p>Đang tải…</p></section>;
  const failed = d.items.filter((i) => i.canRetry).length;
  return (
    <section>
      <p><Link to="/revocations">‹ Danh sách đợt thu hồi</Link></p>
      <h1>Đợt thu hồi #{batchId}</h1>
      <p>Trạng thái: <b>{BATCH_VI[d.status]}</b> · {d.items.length} tài khoản</p>
      <ErrorBox error={err} />
      {d.status === 'VALIDATED' && <div className="card"><p>Danh sách đã kiểm tra nhưng chưa được xác nhận.</p><Link to={`/revoke?batch=${batchId}`} className="btn">Mở bản xem trước để xác nhận</Link></div>}
      {d.status === 'NOTICE_PENDING' && !running && <div className="card"><p>Thư thông báo PL.01 chưa được gửi. Sau khi gửi, tài khoản sẽ bị xóa sau 30 ngày.</p><button onClick={() => { if (window.confirm(`Gửi thông báo PL.01 cho ${d.items.length} tài khoản?`)) act('notifications'); }}>Gửi thông báo PL.01 hàng loạt</button></div>}
      {failed > 0 && !running && <div className="card"><p>{failed} thư gửi lỗi, tài khoản tương ứng chưa được đặt lịch xóa.</p><button onClick={() => act('notifications/retry')}>Gửi lại thư lỗi</button></div>}
      {jobId && <div className="card"><h2>Tiến độ gửi thông báo</h2><JobProgress key={jobId} jobId={jobId} onDone={() => { load().then(() => setRunning(false)); }} /></div>}
      <table><thead><tr><th>Dòng</th><th>Email</th><th>Họ tên</th><th>Tài khoản</th><th>Thư PL.01</th><th>Ngày dự kiến xóa</th></tr></thead>
        <tbody>{d.items.map((i) => <tr key={i.row} className={i.noticeStatus === 'FAILED' ? 'err' : ''}><td>{i.row}</td><td>{i.email}</td><td>{i.fullName}</td><td>{STATUS_VI[i.accountStatus]}</td>
          <td>{NOTICE_VI[i.noticeStatus]}{i.lastError ? ` – ${i.lastError}` : ''}</td><td>{i.scheduledDeletionDate ? i.scheduledDeletionDate.split('-').reverse().join('/') : '—'}</td></tr>)}</tbody></table>
    </section>
  );
}
