"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

function ruleTier(conf) {
  if (conf >= 1.0) return "HIGH";
  if (conf >= 0.7) return "MEDIUM";
  return "LOW";
}

export default function BomPage({ params }) {
  const { id } = params;
  const router = useRouter();
  const [data, setData] = useState(null);
  const [reason, setReason] = useState("");
  const [reviewer, setReviewer] = useState("생산담당자");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  function load() {
    api.getBom(id).then(setData).catch((e) => setError(e.message));
  }

  useEffect(load, [id]);

  async function handleDecision(decision) {
    setBusy(true);
    setError(null);
    try {
      await api.approveBom(id, { decision, reviewer, reason: reason || undefined });
      if (decision === "APPROVE") {
        router.push(`/drawings/${id}/quote`);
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

  const { bom, bom_approval } = data;
  const tier = ruleTier(bom.rule_confidence);

  return (
    <div className="container">
      <h1>③ BOM·Routing 검토 — {id}</h1>
      <div className="stepper">
        <span className="step done">① 업로드</span>
        <span className="step done">② 객체 검증</span>
        <span className="step active">③ BOM·Routing</span>
        <span className="step">④ 견적</span>
        <span className="step">⑤ 피드백</span>
      </div>
      {error && <div className="error">{error}</div>}

      <div className="card">
        <h2>
          Rule Engine 매칭 결과 <span className={`badge ${tier}`}>{tier} (rule_confidence: {bom.rule_confidence})</span>{" "}
          <span className={`badge ${bom_approval}`}>{bom_approval}</span>
        </h2>
        {bom.coverage_gap && <p className="error">매칭 규칙 0건(커버리지 공백) 항목 존재 — 수작업 확인 필요</p>}
        {bom.core_process_missing && <p className="error">필수 공정(절단/검사) 누락 — 하드 검증 실패</p>}

        <h2 style={{ marginTop: 16 }}>자재 선정</h2>
        {bom.material_selection ? (
          <table>
            <tbody>
              <tr><th>품목코드</th><td>{bom.material_selection.payload.item_code}</td></tr>
              <tr><th>설명</th><td>{bom.material_selection.payload.description}</td></tr>
              <tr><th>적용 규칙</th><td>{bom.material_selection.rule_id}</td></tr>
            </tbody>
          </table>
        ) : <p>매칭된 자재 규칙 없음</p>}

        <h2 style={{ marginTop: 16 }}>공정 (Processes)</h2>
        <table>
          <thead><tr><th>공정</th><th>공수/수량</th><th>적용 규칙</th></tr></thead>
          <tbody>
            {bom.processes.map((p) => (
              <tr key={p.rule_id}><td>{p.name}</td><td>{p.qty ?? "-"}</td><td>{p.rule_id}</td></tr>
            ))}
          </tbody>
        </table>

        <h2 style={{ marginTop: 16 }}>Routing — {bom.routing.name}</h2>
        <p>{bom.routing.steps.join(" → ")}</p>
      </div>

      {bom_approval === "PENDING" && (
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
          <button className="primary" disabled={busy} onClick={() => handleDecision("APPROVE")}>승인</button>{" "}
          <button className="danger" disabled={busy} onClick={() => handleDecision("REJECT")}>반려</button>
        </div>
      )}
      {bom_approval === "APPROVED" && (
        <button className="primary" onClick={() => router.push(`/drawings/${id}/quote`)}>견적 화면으로 이동</button>
      )}
    </div>
  );
}
