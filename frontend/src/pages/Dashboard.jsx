import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, BATCH_VI, STATUS_VI, TYPE_VI, fmt } from '../api.js';
import { ErrorBox } from '../components.jsx';

const JOB_VI = { CREATE_ACCOUNTS: 'Khởi tạo tài khoản', PRESERVE_ACCOUNTS: 'Bảo lưu tài khoản', SEND_NOTICES: 'Gửi thông báo PL.01', DELETE_ACCOUNTS: 'Xóa tài khoản đến hạn' };
const JOB_STATUS_VI = { QUEUED: 'Đang chờ', RUNNING: 'Đang chạy' };
const WIZARD_OF = { CREATE: '/create', PRESERVE: '/preserve', REVOKE: '/revoke' };
/** Đợt mới kiểm tra: mở lại bản xem trước để xác nhận tiếp; đợt đã xác nhận: xem đợt thu hồi hoặc hồ sơ công việc. */
const linkOf = (b) => (b.status === 'VALIDATED' ? `${WIZARD_OF[b.processType]}?batch=${b.batchId}` : b.processType === 'REVOKE' ? `/revocations/${b.batchId}` : '/records');

/** Tổng quan: thống kê tài khoản theo trạng thái, tác vụ đang chạy, cảnh báo xóa lỗi (E-DELETE) và lịch sử gần đây. */
export default function Dashboard() {
  const [data, setData] = useState(null); const [err, setErr] = useState(null);
  useEffect(() => {
    let stop = false;
    const load = () => api.get('/dashboard').then((d) => { if (!stop) { setData(d); setErr(null); } }).catch((e) => { if (!stop) setErr(e); });
    load();
    const t = setInterval(load, 5000); // làm mới để thấy tiến độ tác vụ nền
    return () => { stop = true; clearInterval(t); };
  }, []);
  if (err && !data) return <ErrorBox error={err} />;
  if (!data) return <p>Đang tải…</p>;
  return (
    <section>
      <h1>Tổng quan</h1>
      <ErrorBox error={err} />
      {data.deleteWarning && (
        <div className="alert warn" role="alert">
          <strong>{data.deleteWarning.code}: </strong>{data.deleteWarning.message}
          <ul>{data.overdue.map((a) => <li key={a.emailId}>{a.emailAddress} (hạn xóa {a.scheduledDeletionDate.split('-').reverse().join('/')})</li>)}</ul>
          <Link to="/revocations">Xem mục Thu hồi ›</Link>
        </div>
      )}
      <div className="stats">
        {Object.entries(STATUS_VI).map(([k, label]) => (
          <Link key={k} to={`/accounts?status=${k}`} className="stat card"><b>{data.accountsByStatus[k] ?? 0}</b><span>{label}</span></Link>
        ))}
      </div>
      <h2>Chọn nghiệp vụ</h2>
      <p className="row">
        <Link to="/create" className="btn">Khởi tạo tài khoản</Link>
        <Link to="/preserve" className="btn">Bảo lưu tài khoản</Link>
        <Link to="/revocations" className="btn">Thu hồi tài khoản</Link>
      </p>
      <h2>Tác vụ đang chạy</h2>
      <table><thead><tr><th>Mã</th><th>Loại</th><th>Trạng thái</th><th>Tiến độ</th></tr></thead>
        <tbody>{data.activeJobs.map((j) => <tr key={j.jobId}><td>#{j.jobId}</td><td>{JOB_VI[j.jobType]}</td><td>{JOB_STATUS_VI[j.status]}</td><td>{j.succeeded + j.failed}/{j.total} ({j.failed} lỗi)</td></tr>)}
          {!data.activeJobs.length && <tr><td colSpan="4" className="muted">Không có tác vụ nào đang chạy.</td></tr>}</tbody></table>
      <h2>Lịch sử gần đây</h2>
      <table><thead><tr><th>Đợt</th><th>Quy trình</th><th>Tải lên lúc</th><th>Số dòng</th><th>Trạng thái</th></tr></thead>
        <tbody>{data.recentBatches.map((b) => <tr key={b.batchId}><td>#{b.batchId}</td><td><Link to={linkOf(b)}>{TYPE_VI[b.processType]}</Link></td><td>{fmt(b.uploadedAt)}</td><td>{b.total}</td><td>{BATCH_VI[b.status]}</td></tr>)}
          {!data.recentBatches.length && <tr><td colSpan="5" className="muted">Chưa có đợt xử lý nào.</td></tr>}</tbody></table>
    </section>
  );
}
