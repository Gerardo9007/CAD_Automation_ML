"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

function fmt(n) {
  return n?.toLocaleString("ko-KR");
}

export default function FeedbackPage({ params }) {
  const { id } = params;
  const [data, setData] = useState(null);
  const [actualCost, setActualCost] = useState("");
  const [actualTime, setActualTime] = useState("");
  const [reporter, setReporter] = useState("생산담당자");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  function load() {
    api.getFeedback(id).then(setData).catch((e) => setError(e.message));
  }

  useEffect(load, [id]);

  async function handleSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.submitFeedback(id, {
        actual_cost_krw: Number(actualCost),
        actual_time_sec: Number(actualTime),
        reporter,
        retrain_reason: reason || undefined,
      });
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <div className="container"><div className="error">{error}</div></div>;
  if (!data) return <div className="container">불러오는 중...</div>;

  return (
    <div className="container">
      <h1>⑤ 생산실적 피드백 — {id}</h1>
      <div className="stepper">
        <span className="step done">① 업로드</span>
        <span className="step done">② 객체 검증</span>
        <span className="step done">③ BOM·Routing</span>
        <span className="step done">④ 견적</span>
        <span className="step active">⑤ 피드백</span>
      </div>
      {error && <div className="error">{error}</div>}

      {data.feedback ? (
        <div className="card">
          <h2>예상 대비 실제 비교</h2>
          <table>
            <tbody>
              <tr><th>예상원가</th><td>{fmt(data.feedback.estimated_cost_krw)}원</td></tr>
              <tr><th>실제원가</th><td>{fmt(data.feedback.actual_cost_krw)}원</td></tr>
              <tr><th>원가 오차율</th><td>{data.feedback.cost_variance_pct}%</td></tr>
              <tr><th>예상시간</th><td>{data.feedback.estimated_time_sec}초</td></tr>
              <tr><th>실제시간</th><td>{data.feedback.actual_time_sec}초</td></tr>
              <tr><th>시간 오차율</th><td>{data.feedback.time_variance_pct}%</td></tr>
              <tr>
                <th>재학습 대상</th>
                <td>
                  <span className={`badge ${data.feedback.retrain_flag ? "LOW" : "HIGH"}`}>
                    {data.feedback.retrain_flag ? "YES (오차 10% 초과)" : "NO"}
                  </span>
                  {data.feedback.retrain_reason ? ` — ${data.feedback.retrain_reason}` : ""}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      ) : (
        <div className="card">
          <h2>실적 입력</h2>
          <p className="hint">승인된 견적 건에 한해 실적 입력이 활성화됩니다.</p>
          <form onSubmit={handleSubmit}>
            <div className="field">
              <label>실제 원가(원)</label>
              <input type="number" value={actualCost} onChange={(e) => setActualCost(e.target.value)} required />
            </div>
            <div className="field">
              <label>실제 소요시간(초)</label>
              <input type="number" value={actualTime} onChange={(e) => setActualTime(e.target.value)} required />
            </div>
            <div className="field">
              <label>입력자</label>
              <input value={reporter} onChange={(e) => setReporter(e.target.value)} />
            </div>
            <div className="field">
              <label>재학습 사유(선택)</label>
              <input value={reason} onChange={(e) => setReason(e.target.value)} />
            </div>
            <button className="primary" type="submit" disabled={busy}>실적 등록</button>
          </form>
        </div>
      )}
    </div>
  );
}
