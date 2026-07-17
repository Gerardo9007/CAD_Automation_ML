"use client";
import { useState } from "react";
import { api } from "@/lib/api";

const EXAMPLES = [
  "STS304 1.6T 재고 충분한가?",
  "출하 가능한 LOT 알려줘",
  "전체 재고 현황 알려줘",
  "납기 지연 위험 있어?",
];

export default function AgentPage() {
  const [query, setQuery] = useState("");
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);

  async function ask(q) {
    if (!q.trim()) return;
    setBusy(true);
    try {
      const res = await api.queryAgent({ query: q, material_code: "MAT-STS304-1.6T", required_kg: 1000 });
      setHistory((h) => [...h, { query: q, response: res }]);
      setQuery("");
    } catch (err) {
      setHistory((h) => [...h, { query: q, response: { answer_summary: `오류: ${err.message}`, out_of_scope: true } }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="container">
      <h1>입고·재고·출하 AI Agent 질의</h1>
      <p className="hint">
        조회·분석·추천 전용 Agent입니다(자동 발주/출하승인 불가). 모든 응답에 기준시각·근거·신뢰도·최종승인 필요 여부가
        강제로 포함됩니다. ERP/MES 연계 전이라 소량의 mock 재고/LOT 데이터로 응답합니다.
      </p>

      <div className="card">
        <div className="field">
          <label>예시 질의</label>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" style={{ marginRight: 6, marginBottom: 6 }} onClick={() => ask(ex)}>
              {ex}
            </button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); ask(query); }}>
          <div className="field">
            <label>직접 질의</label>
            <input style={{ width: "100%" }} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="예: 이 잔넬 500개 생산에 필요한 자재가 충분한가?" />
          </div>
          <button className="primary" type="submit" disabled={busy}>{busy ? "조회 중..." : "질의"}</button>
        </form>
      </div>

      {history.slice().reverse().map((h, i) => (
        <div className="card" key={i}>
          <h2>Q. {h.query}</h2>
          <p>
            <span className={`badge ${h.response.answer_confidence_tier || "LOW"}`}>
              {h.response.answer_confidence_tier || "N/A"}
            </span>{" "}
            {h.response.out_of_scope && <span className="badge MANUAL">지원 범위 밖</span>}
          </p>
          <p><strong>{h.response.answer_summary}</strong></p>
          {h.response.evidence && h.response.evidence.length > 0 && (
            <>
              <h2 style={{ marginTop: 12 }}>근거</h2>
              {h.response.evidence.map((e, j) => (
                <div className="evidence-item" key={j}>
                  [{e.source_type}] {e.source_ref} — {e.excerpt_or_value} (기준시각: {e.as_of})
                </div>
              ))}
            </>
          )}
          {h.response.as_of_baseline && (
            <p className="hint">
              기준시각: {h.response.as_of_baseline} · 권한범위: {h.response.permission_scope} ·{" "}
              {h.response.requires_human_approval ? "본 답변은 참고용이며 최종 승인은 담당자가 수행" : ""}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}
