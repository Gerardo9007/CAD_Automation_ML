"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

function tierFromScore(score) {
  if (score === undefined || score === null) return "MEDIUM";
  if (score >= 0.95) return "HIGH";
  if (score >= 0.8) return "MEDIUM";
  return "LOW";
}

export default function VerifyPage({ params }) {
  const { id } = params;
  const router = useRouter();
  const [data, setData] = useState(null);
  const [roundHoles, setRoundHoles] = useState(0);
  const [slotHoles, setSlotHoles] = useState(0);
  const [reviewer, setReviewer] = useState("품질담당자");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.getVerification(id).then((d) => {
      setData(d);
      setRoundHoles(d.parsing.round_holes);
      setSlotHoles(d.parsing.slot_holes);
    }).catch((e) => setError(e.message));
  }, [id]);

  async function handleSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.submitVerification(id, {
        round_hole_count: Number(roundHoles),
        slot_hole_count: Number(slotHoles),
        reviewer,
        note: note || null,
      });
      router.push(`/drawings/${id}/bom`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <div className="container"><div className="error">{error}</div></div>;
  if (!data) return <div className="container">불러오는 중...</div>;

  const { parsing, vision } = data;
  const overall = vision.overall_confidence;
  const tier = tierFromScore(overall);
  const needsReview = overall < 0.8;

  return (
    <div className="container">
      <h1>② 객체 검증 — {id}</h1>
      <div className="stepper">
        <span className="step done">① 업로드</span>
        <span className="step active">② 객체 검증</span>
        <span className="step">③ BOM·Routing</span>
        <span className="step">④ 견적</span>
        <span className="step">⑤ 피드백</span>
      </div>
      {error && <div className="error">{error}</div>}

      <div className="card">
        <h2>Parsing + Vision/OCR 결합 결과 <span className={`badge ${tier}`}>{tier} ({overall})</span></h2>
        {needsReview && <p className="hint">신뢰도 80% 미만 — 담당자 검증이 필수입니다(강조 표시).</p>}
        <table>
          <tbody>
            <tr><th>재질 / 두께</th><td>{parsing.material} / {parsing.thickness_mm}mm</td></tr>
            <tr><th>제품 길이 / 폭</th><td>{parsing.product_length_mm}mm / {parsing.product_width_mm}mm</td></tr>
            <tr><th>공차 등급</th><td>{parsing.tolerance_grade}</td></tr>
            <tr><th>용접 길이</th><td>{parsing.weld_length_mm}mm ({parsing.weld_mark_count}개소)</td></tr>
            <tr><th>Vision 인식 합치율</th><td>{vision.vision_agreement_rate}</td></tr>
            <tr><th>OCR 필드 정확도</th><td>{vision.ocr_field_accuracy}</td></tr>
          </tbody>
        </table>

        {parsing.warnings.length > 0 && (
          <>
            <h2 style={{ marginTop: 16 }}>⚠ 경고 ({parsing.warnings.length})</h2>
            {parsing.warnings.map((w, i) => (
              <div key={i} className="evidence-item">[{w.code}] {w.message}</div>
            ))}
          </>
        )}

        {vision.conflicts.length > 0 && (
          <>
            <h2 style={{ marginTop: 16 }}>⚠ Parsing vs Vision 충돌</h2>
            {vision.conflicts.map((c, i) => (
              <div key={i} className="evidence-item">
                {c.field}: Parsing={c.parsing_value} vs Vision={c.vision_value} → {c.resolution}
              </div>
            ))}
          </>
        )}
      </div>

      <div className="card">
        <h2>담당자 수정 및 확인</h2>
        <form onSubmit={handleSubmit}>
          <div className="field">
            <label>원형 홀 수량 (field_confidence: {vision.field_confidence.round_hole_count})</label>
            <input type="number" value={roundHoles} onChange={(e) => setRoundHoles(e.target.value)} />
          </div>
          <div className="field">
            <label>슬롯 홀 수량 (field_confidence: {vision.field_confidence.slot_hole_count})</label>
            <input type="number" value={slotHoles} onChange={(e) => setSlotHoles(e.target.value)} />
          </div>
          <div className="field">
            <label>담당자</label>
            <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </div>
          <div className="field">
            <label>비고</label>
            <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} style={{ width: "100%" }} />
          </div>
          <button className="primary" type="submit" disabled={busy}>
            {busy ? "처리 중..." : "검증 확인 및 다음 단계로"}
          </button>
        </form>
      </div>
    </div>
  );
}
