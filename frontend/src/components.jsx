import React, { useEffect, useState } from 'react';
import { api } from './api.js';

export function ErrorBox({ error }) {
  if (!error) return null;
  return <div className="alert error" role="alert">{error.message}{error.code && <span className="code"> (mã lỗi {error.code})</span>}</div>;
}
/** Hiển thị tiến độ của một tác vụ nền bằng cách hỏi lại máy chủ mỗi giây. */
export function JobProgress({ jobId, onDone }) {
  const [job, setJob] = useState(null); const [err, setErr] = useState(null);
  useEffect(() => {
    let stop = false;
    async function tick() {
      try {
        const j = await api.get(`/jobs/${jobId}`);
        if (stop) return; setJob(j); setErr(null);
        if (j.status === 'DONE' || j.status === 'FAILED') { onDone && onDone(j); return; }
      } catch (e) { if (stop) return; setErr(e); if (e.status) return; } // mất mạng tạm thời: báo lỗi rồi hỏi lại tiếp
      setTimeout(tick, 1000);
    }
    tick();
    return () => { stop = true; };
  }, [jobId]);
  if (err && !job) return <ErrorBox error={err} />;
  if (!job) return <p>Đang khởi động tác vụ…</p>;
  const done = job.succeeded + job.failed; const pct = job.total ? Math.round((done / job.total) * 100) : (job.status === 'DONE' ? 100 : 0);
  return (
    <div className="job">
      <ErrorBox error={err} />
      <div className={`bar ${job.status === 'DONE' ? (job.failed ? 'partial' : 'done') : job.status === 'FAILED' ? 'failed' : ''}`}><div style={{ width: `${pct}%` }} /></div>
      <p>{job.status === 'QUEUED' ? 'Đang chờ xử lý…' : job.status === 'RUNNING' ? 'Đang xử lý…' : job.status === 'DONE' ? 'Hoàn tất.' : 'Tác vụ thất bại.'} Đã xử lý {done}/{job.total}: <b>{job.succeeded}</b> thành công, <b>{job.failed}</b> lỗi.</p>
      {job.warning && <div className="alert warn">{job.warning.message}</div>}
      {job.errors && job.errors.length > 0 && <details open><summary>Danh sách lỗi ({job.errors.length})</summary><ul>{job.errors.map((e, i) => <li key={i}>{e.row ? `Dòng ${e.row}: ` : ''}{e.message}</li>)}</ul></details>}
    </div>
  );
}

/** Ô chọn tệp hiển thị tiếng Việt, thay cho nút mặc định của trình duyệt. */
export function FileInput({ accept, file, onChange }) {
  return (
    <span className="file-input">
      <label className="btn secondary">Chọn tệp<input type="file" accept={accept} onChange={(e) => onChange(e.target.files[0] || null)} /></label>
      <span className={file ? '' : 'muted'}>{file ? file.name : 'Chưa chọn tệp'}</span>
    </span>
  );
}
