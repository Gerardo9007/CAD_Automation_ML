"""견적 산출 엔진 (spec.md 6단계, dev-bom-quote-engine.md §3-5).

Rule 기반 표준원가 산식은 실제 계산이다. XGBoost 학습/서빙/SHAP은 이 PoC
슬라이스에서 학습 데이터가 없으므로 결정론적(drawing_id 시드) mock으로
대체하되, §4의 Rule-ML 편차 통합 로직은 실제로 적용한다.
"""
import hashlib

PUNCH_UNIT_COST_KRW = 350.0
FORMING_PASS_COST_KRW = 8000.0
WELD_COST_PER_SEC_KRW = 45.0
CUT_COST_PER_SEC_KRW = 20.0
INSPECT_COST_PER_SEC_KRW = 25.0
PACKAGING_BASE_KRW = 15000.0
PACKAGING_PER_UNIT_KRW = 300.0
OVERHEAD_RATE = 0.12
MARGIN_RATE = 0.15

URGENCY_SURCHARGE = {"NORMAL": 0.0, "URGENT": 0.08, "TOP_PRIORITY": 0.18}

KNOWN_MATERIALS = {"STS304", "SPCC", "SGCC"}


def _seed_for(drawing_id: str) -> int:
    return int(hashlib.sha256((drawing_id + ":cost").encode()).hexdigest()[:8], 16)


def _rule_cost_breakdown(feature_vector: dict, bom: dict) -> dict:
    derived = feature_vector["derived"]
    order_qty = feature_vector.get("order_qty", 1)

    material_cost = derived["raw_material_qty_kg"] * feature_vector["unit_material_price_krw_per_kg"]
    punch_cost = derived["punch_count_total"] * PUNCH_UNIT_COST_KRW
    forming_cost = derived["forming_pass_count"] * FORMING_PASS_COST_KRW
    weld_cost = derived["weld_time_sec"] * WELD_COST_PER_SEC_KRW
    cut_cost = derived["cut_time_sec"] * CUT_COST_PER_SEC_KRW
    inspection_cost = derived["inspection_time_sec"] * INSPECT_COST_PER_SEC_KRW
    packaging_cost = PACKAGING_BASE_KRW + PACKAGING_PER_UNIT_KRW * min(order_qty, derived["batch_size"] or 1)

    subtotal = material_cost + punch_cost + forming_cost + weld_cost + cut_cost + inspection_cost + packaging_cost
    urgency_rate = URGENCY_SURCHARGE.get(feature_vector.get("urgency_level", "NORMAL"), 0.0)
    subtotal *= (1 + urgency_rate)

    overhead = subtotal * OVERHEAD_RATE
    margin = (subtotal + overhead) * MARGIN_RATE
    total = subtotal + overhead + margin

    return {
        "material_cost_krw": round(material_cost, 0),
        "punch_cost_krw": round(punch_cost, 0),
        "forming_cost_krw": round(forming_cost, 0),
        "weld_cost_krw": round(weld_cost, 0),
        "cut_cost_krw": round(cut_cost, 0),
        "inspection_cost_krw": round(inspection_cost, 0),
        "packaging_cost_krw": round(packaging_cost, 0),
        "urgency_surcharge_rate": urgency_rate,
        "overhead_krw": round(overhead, 0),
        "margin_krw": round(margin, 0),
        "total_krw": round(total, 0),
    }


def _mock_ml_estimate(drawing_id: str, estimate_rule: float, material_code: str):
    """Stand-in for the XGBoost Inference Service (dev-bom-quote-engine.md §3).

    No trained model/historical actuals exist yet in this PoC, so a
    deterministic seeded deviation approximates 'what a converged model might
    predict', purely to exercise the Rule-vs-ML integration logic in §4.
    """
    seed = _seed_for(drawing_id)
    noise_pct = ((seed % 1600) / 100.0 - 8.0) / 100.0  # -8% .. +8%, deterministic
    out_of_distribution = material_code not in KNOWN_MATERIALS
    estimate_ml = estimate_rule * (1 + noise_pct) if not out_of_distribution else None
    return estimate_ml, out_of_distribution, noise_pct


def _integrate_rule_ml(estimate_rule: float, estimate_ml, out_of_distribution: bool):
    if out_of_distribution or estimate_ml is None:
        return {
            "final_estimate_krw": round(estimate_rule, 0),
            "deviation_pct": None,
            "integration_note": "ML out_of_distribution — Rule 값만 사용, 신뢰도 하향",
            "force_manual_review": True,
        }

    deviation_pct = abs(estimate_ml - estimate_rule) / estimate_rule * 100 if estimate_rule else 0.0

    if deviation_pct <= 5:
        final = 0.7 * estimate_rule + 0.3 * estimate_ml
        note = "편차 5% 이내 — 가중평균(Rule 0.7 : ML 0.3) 채택"
        force_manual = False
    elif deviation_pct <= 15:
        final = estimate_rule
        note = "편차 5~15% — ML은 참고정보, Rule값 채택 + 담당자 검토 플래그"
        force_manual = False
    else:
        final = estimate_rule
        note = "편차 15% 초과 — 이상편차, 자동 확정 금지(강제 담당자 확인)"
        force_manual = True

    return {
        "final_estimate_krw": round(final, 0),
        "deviation_pct": round(deviation_pct, 2),
        "integration_note": note,
        "force_manual_review": force_manual,
    }


def _mock_shap(cost_breakdown: dict, feature_vector: dict):
    """Mock SHAP TreeExplainer output (dev-bom-quote-engine.md §5) — attribution
    proportional to each cost component's share of the rule-based subtotal,
    which is a defensible stand-in until a trained model exists."""
    components = {
        "재질(material_code)": cost_breakdown["material_cost_krw"],
        "두께(thickness_mm)": cost_breakdown["material_cost_krw"] * 0.15,
        "제품 길이(product_length_mm)": cost_breakdown["cut_cost_krw"],
        "홀 수량(round_hole_count+slot_hole_count)": cost_breakdown["punch_cost_krw"],
        "용접 길이(weld_length_mm)": cost_breakdown["weld_cost_krw"],
        "긴급도(urgency_level)": cost_breakdown["material_cost_krw"] * cost_breakdown["urgency_surcharge_rate"],
    }
    ranked = sorted(components.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
    total = sum(abs(v) for _, v in ranked) or 1.0
    return [
        {"feature": k, "contribution_krw": round(v, 0), "direction": "+" if v >= 0 else "-",
         "share_pct": round(abs(v) / total * 100, 1)}
        for k, v in ranked
    ]


def compute_quote(feature_vector: dict, bom: dict) -> dict:
    cost_breakdown = _rule_cost_breakdown(feature_vector, bom)
    estimate_rule = cost_breakdown["total_krw"]

    estimate_ml, ood, noise_pct = _mock_ml_estimate(
        feature_vector["drawing_id"], estimate_rule, feature_vector["material_code"]
    )
    integration = _integrate_rule_ml(estimate_rule, estimate_ml, ood)
    shap = _mock_shap(cost_breakdown, feature_vector)

    return {
        "drawing_id": feature_vector["drawing_id"],
        "cost_breakdown": cost_breakdown,
        "estimate_rule_krw": round(estimate_rule, 0),
        "estimate_ml_krw": round(estimate_ml, 0) if estimate_ml is not None else None,
        "out_of_distribution": ood,
        **integration,
        "shap_top_factors": shap,
        "model_note": "XGBoost/SHAP은 학습 데이터 부재로 mock — 재학습 파이프라인 가동 전까지 참고용",
    }
