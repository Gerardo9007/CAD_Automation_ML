"""신뢰도 기반 반자동 승인 로직 (intro.md, dev-bom-quote-engine.md §6).

confidence_tier(HIGH/MEDIUM/LOW)는 점수 구간, approval_stage(AUTO/REVIEW/MANUAL)는
그 결과로 라우팅되는 워크플로 상태로 개념을 분리하되 값은 문서 전반에서 동일하게
유지한다 (README.md 정합성 점검 #1 반영).
"""

AUTO_THRESHOLD = 0.95
REVIEW_THRESHOLD = 0.80
OVERRIDE_CAP = 0.80  # 이상탐지 플래그 발생 시 강제 상한


def route(vision_overall_confidence: float, bom: dict, quote: dict) -> dict:
    """조합 신뢰도 산정 + 강제 하향 override 규칙 (§6.1~6.2)."""
    rule_matching_confidence = bom["rule_confidence"]
    deviation_pct = quote.get("deviation_pct")
    deviation_penalty = 0.0
    if deviation_pct is not None:
        if deviation_pct > 15:
            deviation_penalty = 1.0
        elif deviation_pct > 5:
            deviation_penalty = 0.15

    overall_confidence = (
        0.5 * vision_overall_confidence
        + 0.4 * rule_matching_confidence
        + 0.1 * max(0.0, 1 - deviation_penalty)
    )

    overrides = []
    forced_stage = None

    if bom.get("coverage_gap"):
        overrides.append("매칭 규칙 0건(커버리지 공백) — 수작업 BOM 전환")
        forced_stage = "MANUAL"
    if bom.get("core_process_missing"):
        overrides.append("필수 공정(절단/검사) 누락 — 하드 검증 실패")
        forced_stage = "MANUAL"
    if quote.get("out_of_distribution"):
        overrides.append("ML out_of_distribution — 신뢰도 상한 캡")
        overall_confidence = min(overall_confidence, OVERRIDE_CAP)
    if quote.get("force_manual_review") and deviation_pct is not None and deviation_pct > 15:
        overrides.append(f"Rule-ML 편차 {deviation_pct}% 초과 — 강제 담당자 확인")
        forced_stage = "MANUAL"
    elif deviation_pct is not None and 5 < deviation_pct <= 15 and forced_stage is None:
        overrides.append(f"Rule-ML 편차 {deviation_pct}% — 담당자 검토 권장")
        if overall_confidence >= AUTO_THRESHOLD:
            forced_stage = "REVIEW"

    overall_confidence = round(overall_confidence, 3)

    if forced_stage:
        approval_stage = forced_stage
    elif overall_confidence >= AUTO_THRESHOLD:
        approval_stage = "AUTO"
    elif overall_confidence >= REVIEW_THRESHOLD:
        approval_stage = "REVIEW"
    else:
        approval_stage = "MANUAL"

    if overall_confidence >= AUTO_THRESHOLD and approval_stage == "AUTO":
        confidence_tier = "HIGH"
    elif overall_confidence >= REVIEW_THRESHOLD:
        confidence_tier = "MEDIUM"
    else:
        confidence_tier = "LOW"
    if approval_stage == "MANUAL" and confidence_tier == "HIGH":
        confidence_tier = "MEDIUM"  # override forced MANUAL despite high raw score

    return {
        "overall_confidence": overall_confidence,
        "confidence_tier": confidence_tier,
        "approval_stage": approval_stage,
        "overrides_applied": overrides,
    }
