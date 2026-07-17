"""입고·재고·출하 AI Agent — RAG stub (spec.md 7단계, dev-agent-integration.md).

No ERP/MES batch feed exists yet, so the "Structured Query Layer" (§1.2 1계층)
queries a small hardcoded inventory/LOT dataset instead of a real data mart.
The important, non-mocked part is the response CONTRACT: every answer is
forced through the JSON schema in §2.1 (evidence, as_of_baseline,
requires_human_approval, permission_scope, out_of_scope) so the guardrails
described in problem.md ("Agent 환각 방지") are structurally enforced, not
just prompted for.
"""
from datetime import datetime, timezone

MOCK_INVENTORY = {
    "MAT-STS304-1.6T": {"available_kg": 1250.0, "warehouse": "원자재 A동"},
    "MAT-STS304-2.0T": {"available_kg": 480.0, "warehouse": "원자재 A동"},
    "MAT-SPCC-1.2T": {"available_kg": 2100.0, "warehouse": "원자재 B동"},
    "MAT-SGCC-1.6T": {"available_kg": 90.0, "warehouse": "원자재 B동"},
}

MOCK_SHIPPABLE_LOTS = [
    {"lot_id": "LOT-2026-0311", "item_code": "MAT-STS304-1.6T", "qc_status": "PASS", "qty": 300},
    {"lot_id": "LOT-2026-0312", "item_code": "MAT-SPCC-1.2T", "qc_status": "PENDING", "qty": 500},
]

BATCH_AS_OF = datetime(2026, 7, 16, 9, 0, tzinfo=timezone.utc).isoformat()

PERMISSION_SCOPE = "자재·구매 담당자 — 원자재/재고 조회 범위(plan-requirements.md 권한 매트릭스)"


def _base_response(answer_summary, tier, score, evidence, out_of_scope=False):
    return {
        "answer_summary": answer_summary,
        "answer_confidence_tier": tier,
        "confidence_score": score,
        "evidence": evidence,
        "as_of_baseline": BATCH_AS_OF,
        "batch_or_realtime": "batch_as_of",
        "requires_human_approval": True,
        "permission_scope": PERMISSION_SCOPE,
        "out_of_scope": out_of_scope,
    }


def answer_query(query: str, required_material: str | None = None, required_kg: float | None = None) -> dict:
    q = query.strip()
    ql = q.lower()

    if required_material and required_material in MOCK_INVENTORY:
        stock = MOCK_INVENTORY[required_material]
        sufficient = required_kg is None or stock["available_kg"] >= required_kg
        summary = (
            f"{required_material} 가용재고 {stock['available_kg']}kg ({stock['warehouse']})"
            + (f" — 요청량 {required_kg}kg 대비 {'충분' if sufficient else '부족'}" if required_kg else "")
        )
        return _base_response(
            summary,
            "HIGH" if sufficient else "MEDIUM",
            0.92 if sufficient else 0.75,
            [{
                "source_type": "재고마스터",
                "source_ref": f"inventory.{required_material}",
                "as_of": BATCH_AS_OF,
                "excerpt_or_value": f"available_kg={stock['available_kg']}, warehouse={stock['warehouse']}",
            }],
        )

    if "재고" in q or "stock" in ql:
        lines = [f"{code}: {v['available_kg']}kg ({v['warehouse']})" for code, v in MOCK_INVENTORY.items()]
        return _base_response(
            "전체 원자재 가용재고 현황(배치 기준): " + "; ".join(lines),
            "HIGH", 0.9,
            [{"source_type": "재고마스터", "source_ref": "inventory.*", "as_of": BATCH_AS_OF,
              "excerpt_or_value": "; ".join(lines)}],
        )

    if "출하" in q or "lot" in ql:
        lines = [f"{l['lot_id']} ({l['item_code']}, QC={l['qc_status']}, {l['qty']}kg)" for l in MOCK_SHIPPABLE_LOTS]
        return _base_response(
            "출하 후보 LOT: " + "; ".join(lines) + " — QC PENDING LOT은 출하 불가",
            "MEDIUM", 0.8,
            [{"source_type": "생산LOT", "source_ref": l["lot_id"], "as_of": BATCH_AS_OF,
              "excerpt_or_value": f"qc_status={l['qc_status']}, qty={l['qty']}"} for l in MOCK_SHIPPABLE_LOTS],
        )

    if "납기" in q or "지연" in q:
        return _base_response(
            "납기위험 분석은 수주·물류 일정 연계(Phase 2 이후) 전까지 이 PoC 슬라이스에서 지원 범위 밖입니다.",
            "LOW", 0.3, [], out_of_scope=True,
        )

    return _base_response(
        "지원 범위 밖 질의입니다 — 담당자 문의가 필요합니다.",
        "LOW", 0.2, [], out_of_scope=True,
    )
