"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

const STAGE_LABEL = {
  UPLOADED: "① 업로드 완료 → 객체 검증 필요",
  VERIFIED: "② 검증 완료 → BOM 생성 필요",
  BOM_READY: "③ BOM 생성됨 → 승인 필요",
  BOM_APPROVED: "③ BOM 승인됨 → 견적 산출 필요",
  QUOTE_READY: "④ 견적 산출됨 → 승인 필요",
  QUOTE_APPROVED: "④ 견적 승인됨 → 실적 피드백 대기",
  FEEDBACK_DONE: "⑤ 피드백 완료",
};

const STAGE_LINK = (id, stage) => {
  if (stage === "UPLOADED") return `/drawings/${id}/verify`;
  if (stage === "VERIFIED" || stage === "BOM_READY") return `/drawings/${id}/bom`;
  if (stage === "BOM_APPROVED" || stage === "QUOTE_READY") return `/drawings/${id}/quote`;
  return `/drawings/${id}/feedback`;
};

export default function DrawingListPage() {
  const [drawings, setDrawings] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.listDrawings().then(setDrawings).catch((e) => setError(e.message));
  }, []);

  return (
    <div className="container">
      <h1>도면 목록</h1>
      <p className="hint">CAD 업로드 → 객체 검증 → BOM·Routing → 견적 → 피드백 5단계 파이프라인 진행 현황입니다.</p>
      {error && <div className="error">{error}</div>}
      <div className="card">
        {drawings === null ? (
          <p>불러오는 중...</p>
        ) : drawings.length === 0 ? (
          <p>
            아직 업로드된 도면이 없습니다. <Link href="/upload">CAD 업로드</Link>에서 시작하세요.
          </p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>도면번호</th>
                <th>재질/두께</th>
                <th>수량</th>
                <th>업로드 시 신뢰도</th>
                <th>진행 단계</th>
              </tr>
            </thead>
            <tbody>
              {drawings.map((d) => (
                <tr key={d.drawing_id}>
                  <td>{d.drawing_id} ({d.revision})</td>
                  <td>{d.material_code} {d.thickness_mm}mm</td>
                  <td>{d.order_qty}</td>
                  <td>{d.overall_confidence_at_upload}</td>
                  <td>
                    <Link href={STAGE_LINK(d.drawing_id, d.stage)}>{STAGE_LABEL[d.stage] || d.stage}</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
