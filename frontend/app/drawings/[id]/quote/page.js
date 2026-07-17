"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

const COST_LABELS = {
  material_cost_krw: "자재비",
  punch_cost_krw: "타공비",
  forming_cost_krw: "성형비",
  weld_cost_krw: "용접비",
  cut_cost_krw: "절단비",
  inspection_cost_krw: "검사비",
  packaging_cost_krw: "포장·물류비",
  overhead_krw: "간접비",
  margin_krw: "마진",
};

function fmt(n) {
  return n?.toLocaleString("ko-KR");
}

export default function QuotePage({ params }) {
  const { id } = params;
  const router = useRouter();
  const [data, setData] = useState(null);
  const [reason, setReason] = useState("");
  const [reviewer, setReviewer] = useState("견적담당자");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  function load() {
    api.getQuote(id).then(setData).catch((e) => setError(e.message));
  }

  useEffect(load, [id]);

  async function handleDecision(decision) {
    setBusy(true);
    setError(null);
    try {
      await api.approveQuote(id, { decision, reviewer, reason: reason || undefined });
      if (decision === "APPROVE") {
        router.push(`/drawings/${id}/feedback`);
      } else {
        load();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <div className="container"><div className="error">{error}</div></div>;
  if (!data) return <div className="container">불러오는 중...</div>;

  const { quote, quote_approval } = data;
  const isManual = quote.approval_stage === "MANUAL";

  return (
    <div className="container">
      <h1>④ 견적 — {id}</h1>
      <div className="stepper">
        <span className="step done">① 업로드</span>
        <span className="step done">② 객체 검증</span>
        <span className="step done">③ BOM·Routing</span>
        <span className="step active">④ 견적</span>
        <span className="step">⑤ 피드백</span>
      </div>
      {error && <div className="error">{error}</div>}

      <div className="card">
        <h2>
          신뢰도 <span className={`badge ${quote.confidence_tier}`}>{quote.confidence_tier}</span>{" "}
          <span className={`badge ${quote.approval_stage}`}>{quote.approval_stage}</span>{" "}
          <span className={`badge ${quote_approval}`}>{quote_approval}</span>
        </h2>
        <p>overall_confidence: {quote.overall_confidence}</p>
        {quote.overrides_applied.length > 0 && (
          <ul>
            {quote.overrides_applied.map((o, i) => <li key={i} className="hint">{o}</li>)}
          </ul>
        )}
        {isManual && (
          <p className="error">
            신뢰도 80% 미만 또는 강제 하향 조건 충족 — 수작업 견적 프로세스로 전환됩니다. 자동 승인 버튼이 비활성화됩니다.
          </p>
        )}

        <h2 style={{ marginTop: 16 }}>원가 구성</h2>
        <table>
          <tbody>
            {Object.entries(COST_LABELS).map(([k, label]) => (
              <tr key={k}><th>{label}</th><td>{fmt(quote.cost_breakdown[k])}원</td></tr>
            ))}
            <tr><th>합계 (Rule)</th><td><strong>{fmt(quote.cost_breakdown.total_krw)}원</strong></td></tr>
          </tbody>
        </table>

        <h2 style={{ marginTop: 16 }}>Rule vs ML(mock XGBoost) 통합</h2>
        <table>
          <tbody>
            <tr><th>Rule 견적</th><td>{fmt(quote.estimate_rule_krw)}원</td></tr>
            <tr><th>ML 예측(mock)</th><td>{quote.estimate_ml_krw ? fmt(quote.estimate_ml_krw) + "원" : "N/A (out_of_distribution)"}</td></tr>
            <tr><th>편차</th><td>{quote.deviation_pct !== null ? `${quote.deviation_pct}%` : "-"}</td></tr>
            <tr><th>최종 견적금액</th><td><strong>{fmt(quote.final_estimate_krw)}원</strong></td></tr>
            <tr><th>통합 근거</th><td>{quote.integration_note}</td></tr>
          </tbody>
        </table>
        <p className="hint">{quote.model_note}</p>

        <h2 style={{ marginTop: 16 }}>SHAP 영향요인 (mock)</h2>
        {quote.shap_top_factors.map((f, i) => (
          <div key={i} className="evidence-item">
            {f.feature}: {f.direction}{fmt(f.contribution_krw)}원 (기여도 {f.share_pct}%)
          </div>
        ))}
      </div>

      {quote_approval === "PENDING" && (
        <div className="card">
          <h2>승인 / 반려</h2>
          <div className="field">
            <label>담당자</label>
            <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </div>
          <div className="field">
            <label>반려 사유 (반려 시 필수)</label>
            <input value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <button className="primary" disabled={busy || isManual} onClick={() => handleDecision("APPROVE")}>
            {isManual ? "자동확정 불가 (수작업 전환)" : "승인"}
          </button>{" "}
          <button className="danger" disabled={busy} onClick={() => handleDecision("REJECT")}>반려</button>
        </div>
      )}
      {quote_approval === "APPROVED" && (
        <button className="primary" onClick={() => router.push(`/drawings/${id}/feedback`)}>피드백 화면으로 이동</button>
      )}
    </div>
  );
}
