import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, TYPE_VI } from '../api.js';
import { ErrorBox, FileInput, JobProgress } from '../components.jsx';

const GUIDE = {
  CREATE: 'Chọn tệp Excel theo mẫu M.01 (Mã sinh viên, Họ và tên, CCCD, Niên khóa, Số điện thoại).',
  PRESERVE: 'Chọn tệp Excel theo mẫu M.02 (Email) và đính kèm Quyết định bảo lưu (.pdf) kèm số và ngày Quyết định.',
  REVOKE: 'Chọn tệp Excel theo mẫu M.02 (Email). Quyết định (.pdf) là tùy chọn. Thư PL.01 được gửi ở Bước 3 sau khi bạn xác nhận.',
};
/** Luồng 3 bước (NF-02): 1) Tải tệp, 2) Xem trước và kiểm tra, 3) Xác nhận và thực hiện. */
export default function ImportWizard({ type }) {
  const [step, setStep] = useState(1); const [finished, setFinished] = useState(false);
  const [file, setFile] = useState(null); const [decision, setDecision] = useState(null);
  const [decisionNo, setNo] = useState(''); const [decisionDate, setDate] = useState('');
  const [preview, setPreview] = useState(null); const [onlyErrors, setOnlyErrors] = useState(false);
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false); const [result, setResult] = useState(null);

  const [params, setParams] = useSearchParams(); const batch = params.get('batch'); // ?batch=...: mở lại danh sách đã kiểm tra nhưng chưa xác nhận
  useEffect(() => {
    if (!batch) return;
    api.get(`/imports/${batch}`).then((p) => {
      if (p.type !== type || p.status !== 'VALIDATED') setErr({ message: 'Danh sách này không còn chờ xác nhận. Hãy chọn tệp mới, hoặc xem kết quả ở mục Hồ sơ công việc.' });
      else { setPreview(p); setStep(2); }
    }).catch(setErr);
  }, [batch]);

  async function upload(e) {
    e.preventDefault(); setErr(null);
    const missing = !file ? 'Vui lòng chọn tệp danh sách (.xlsx).'
      : type === 'PRESERVE' && !decision ? 'Vui lòng đính kèm Quyết định bảo lưu (.pdf).'
      : decision && !decisionNo.trim() ? 'Vui lòng nhập Số Quyết định.'
      : decision && !decisionDate ? 'Vui lòng chọn Ngày ký Quyết định.' : null;
    if (missing) { setErr({ message: missing }); return; }
    setBusy(true);
    try {
      const f = new FormData(); f.append('type', type); f.append('file', file);
      if (decision) { f.append('decision', decision); f.append('decisionNo', decisionNo); f.append('decisionDate', decisionDate); }
      setPreview(await api.upload('/imports', f)); setStep(2);
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  async function load(page, only) {
    setErr(null);
    try { setPreview(await api.get(`/imports/${preview.batchId}?page=${page}&onlyErrors=${only}`)); } catch (x) { setErr(x); }
  }
  /** send = true (chỉ Thu hồi): lưu danh sách rồi gửi PL.01 ngay trong cùng một thao tác (UC-05). */
  async function confirm(send) {
    if (send && !window.confirm(`Gửi thông báo thu hồi PL.01 cho ${preview.total} sinh viên?\n\nTài khoản sẽ bị xóa sau 30 ngày kể từ hôm nay. Thao tác này không thể hoàn tác.`)) return;
    setErr(null); setBusy(true);
    try {
      let out = await api.post(`/imports/${preview.batchId}/confirm`);
      if (send) {
        // Danh sách đã lưu: nếu yêu cầu gửi bị lỗi thì vẫn sang Bước 3, cán bộ gửi lại từ trang đợt thu hồi.
        try { out = await api.post(`/revocations/${preview.batchId}/notifications`); } catch (x) { setErr(x); }
      }
      setResult(out); setStep(3); if (!out.jobId) setFinished(true);
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  const restart = () => { setStep(1); setFile(null); setDecision(null); setPreview(null); setResult(null); setFinished(false); setErr(null); setOnlyErrors(false); setParams({}, { replace: true }); };
  const pages = preview ? Math.max(1, Math.ceil((onlyErrors ? preview.errorCount : preview.total) / preview.pageSize)) : 1;

  return (
    <section>
      <h1>{TYPE_VI[type]} tài khoản email</h1>
      <ol className="steps">{['Tải tệp', 'Xem trước và kiểm tra', 'Xác nhận và thực hiện'].map((s, i) => <li key={s} className={step > i + 1 || (finished && step === i + 1) ? 'done' : step === i + 1 ? 'on' : ''}>{i + 1}. {s}</li>)}</ol>
      <ErrorBox error={err} />
      {step === 1 && (
        <form className="card" onSubmit={upload} noValidate>
          <p>{GUIDE[type]} <button type="button" className="link" onClick={() => api.download(`/templates/${type}`, type === 'CREATE' ? 'M.01.xlsx' : 'M.02.xlsx').catch(setErr)}>Tải mẫu</button></p>
          <div className="field">Tệp danh sách (.xlsx)<FileInput accept=".xlsx" file={file} onChange={setFile} /></div>
          {type !== 'CREATE' && (<>
            <div className="field">Quyết định (.pdf){type === 'PRESERVE' ? ' – bắt buộc' : ' – tùy chọn'}<FileInput accept=".pdf" file={decision} onChange={setDecision} /></div>
            {decision && <div className="row"><label>Số Quyết định<input value={decisionNo} onChange={(e) => setNo(e.target.value)} placeholder="123/QĐ-ĐHYHN" required /></label>
              <label>Ngày ký<input type="date" value={decisionDate} onChange={(e) => setDate(e.target.value)} required /></label></div>}
          </>)}
          <button disabled={busy}>{busy ? 'Đang kiểm tra…' : 'Kiểm tra tệp'}</button>
        </form>
      )}
      {step === 2 && preview && (
        <div className="card">
          <p><b>{preview.total}</b> dòng: <span className="ok">{preview.valid} hợp lệ</span>, <span className={preview.errorCount ? 'bad' : ''}>{preview.errorCount} lỗi</span>.</p>
          {preview.errorCount > 0 && <div className="alert error">Còn dòng lỗi. Sửa tệp theo hướng dẫn ở từng dòng rồi tải lại; chỉ danh sách không lỗi mới được xác nhận.</div>}
          <label className="inline"><input type="checkbox" checked={onlyErrors} onChange={(e) => { setOnlyErrors(e.target.checked); load(1, e.target.checked); }} /> Chỉ hiện dòng lỗi</label>
          <table>
            <thead><tr><th>Dòng</th>{type === 'CREATE' ? <><th>Mã SV</th><th>Họ và tên</th><th>CCCD</th><th>Niên khóa</th></> : <th>Email</th>}<th>Kết quả kiểm tra</th></tr></thead>
            <tbody>{preview.rows.map((r) => (
              <tr key={r.row} className={r.errors.length ? 'err' : ''}><td>{r.row}</td>
                {type === 'CREATE' ? <><td>{r.studentId}</td><td>{r.fullName}</td><td>{r.cccd}</td><td>{r.academicYear}</td></> : <td>{r.email}</td>}
                <td>{r.errors.length ? r.errors.join(' ') : '✓ Hợp lệ'}</td></tr>))}</tbody>
          </table>
          <div className="pager"><button className="secondary" disabled={preview.page <= 1} onClick={() => load(preview.page - 1, onlyErrors)}>‹ Trước</button> Trang {preview.page}/{pages}
            <button className="secondary" disabled={preview.page >= pages} onClick={() => load(preview.page + 1, onlyErrors)}>Sau ›</button></div>
          <div className="row">
            <button className="secondary" onClick={restart}>Tải lại tệp khác</button>
            {type === 'REVOKE' && <button className="secondary" disabled={busy || preview.errorCount > 0} onClick={() => confirm(false)}>Chỉ lưu danh sách (gửi sau)</button>}
            <button disabled={busy || preview.errorCount > 0} onClick={() => confirm(type === 'REVOKE')}>{type === 'REVOKE' ? 'Xác nhận và gửi thông báo PL.01' : `Xác nhận và ${type === 'CREATE' ? 'tạo tài khoản' : 'bảo lưu'}`}</button>
          </div>
        </div>
      )}
      {step === 3 && result && (
        <div className="card">
          {result.jobId ? <><h2>{finished ? 'Hoàn tất' : type === 'REVOKE' ? 'Đang gửi thông báo PL.01' : 'Đang thực hiện'}</h2><JobProgress jobId={result.jobId} onDone={() => setFinished(true)} />
            {finished && type === 'CREATE' && <div className="alert info"><p>Tải danh sách email để giao cho sinh viên. <b>Mật khẩu ban đầu là mã sinh viên</b>; sinh viên phải đổi mật khẩu ở lần đăng nhập đầu.</p>
              <button onClick={() => api.download(`/imports/${preview.batchId}/credentials`, `tai-khoan-lo-${preview.batchId}.xlsx`).catch(setErr)}>Tải danh sách tài khoản (.xlsx)</button></div>}
            {type === 'REVOKE' && <p><Link to={`/revocations/${preview.batchId}`}>Xem chi tiết đợt thu hồi, ngày dự kiến xóa và gửi lại thư lỗi ›</Link></p>}</>
            : <><h2>Đã lưu danh sách thu hồi</h2><p>Trạng thái: <b>Chưa gửi thông báo</b>. Chưa có thư nào được gửi.</p><Link to={`/revocations/${preview.batchId}`}>Đi tới đợt thu hồi để gửi thông báo PL.01 ›</Link></>}
          <p><button className="secondary" onClick={restart}>Xử lý danh sách khác</button></p>
        </div>
      )}
      {type !== 'REVOKE' && step === 1 && <p className="muted">Thu hồi tài khoản: <Link to="/revoke">tải danh sách thu hồi</Link>.</p>}
    </section>
  );
}
