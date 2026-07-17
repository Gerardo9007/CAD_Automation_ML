"""Feature Engine (spec.md 4단계, dev-bom-quote-engine.md §1).

Deterministic, side-effect-free derived-feature calculations from the
combined parsing+vision result. Every formula is registered in
FEATURE_FORMULA_REGISTRY with a version tag so results can be traced back to
the exact formula used (dev-bom-quote-engine.md §1.2 traceability note).
"""

MATERIAL_DENSITY_KG_M3 = {
    "STS304": 7930.0,
    "SPCC": 7850.0,
    "SGCC": 7850.0,
}

MATERIAL_UNIT_PRICE_KRW_PER_KG = {
    "STS304": 4200.0,
    "SPCC": 1350.0,
    "SGCC": 1500.0,
}

FEATURE_FORMULA_REGISTRY = {
    "theoretical_weight_kg": "v1: length_mm * width_mm * thickness_mm * density(material) / 1e9",
    "raw_material_qty_kg": "v1: theoretical_weight_kg * (1 + scrap_rate)",
    "cut_time_sec": "v1: fixed_setup_sec + length_mm * cut_speed_sec_per_mm",
    "punch_count_total": "v1: round_hole_count + slot_hole_count",
    "forming_pass_count": "v1: 1 pass per 1.5mm thickness (C_CHANNEL roll forming), min 1",
    "weld_time_sec": "v1: weld_length_mm * weld_speed_sec_per_mm",
    "inspection_time_sec": "v1: base_inspection_sec + punch_count_total * per_hole_check_sec",
    "batch_size": "v1: min(order_qty, max_batch_capacity)",
}

SCRAP_RATE = 0.05
CUT_SETUP_SEC = 30.0
CUT_SPEED_SEC_PER_MM = 0.02
WELD_SPEED_SEC_PER_MM = 1.2
BASE_INSPECTION_SEC = 60.0
PER_HOLE_CHECK_SEC = 4.0
MAX_BATCH_CAPACITY = 200


def compute_feature_vector(parsing: dict, vision: dict) -> dict:
    material_code = parsing.get("material") or "UNKNOWN"
    thickness_mm = parsing.get("thickness_mm") or 0.0
    length_mm = parsing.get("product_length_mm") or 0.0
    width_mm = parsing.get("product_width_mm") or 0.0
    round_hole_count = parsing.get("round_holes", 0)
    slot_hole_count = parsing.get("slot_holes", 0)
    weld_length_mm = parsing.get("weld_length_mm", 0.0)
    order_qty = parsing.get("order_qty", 1)

    density = MATERIAL_DENSITY_KG_M3.get(material_code, 7850.0)
    theoretical_weight_kg = length_mm * width_mm * thickness_mm * density / 1e9
    raw_material_qty_kg = theoretical_weight_kg * (1 + SCRAP_RATE)
    cut_time_sec = CUT_SETUP_SEC + length_mm * CUT_SPEED_SEC_PER_MM
    punch_count_total = round_hole_count + slot_hole_count
    forming_pass_count = max(1, round(thickness_mm / 1.5))
    weld_time_sec = weld_length_mm * WELD_SPEED_SEC_PER_MM
    inspection_time_sec = BASE_INSPECTION_SEC + punch_count_total * PER_HOLE_CHECK_SEC
    batch_size = min(order_qty, MAX_BATCH_CAPACITY)

    derived = {
        "raw_material_qty_kg": round(raw_material_qty_kg, 3),
        "theoretical_weight_kg": round(theoretical_weight_kg, 3),
        "cut_time_sec": round(cut_time_sec, 1),
        "punch_count_total": punch_count_total,
        "forming_pass_count": forming_pass_count,
        "weld_time_sec": round(weld_time_sec, 1),
        "inspection_time_sec": round(inspection_time_sec, 1),
        "batch_size": batch_size,
    }

    field_confidence = dict(vision.get("field_confidence", {}))
    weights = {"material_code": 0.3, "thickness_mm": 0.3, "round_hole_count": 0.2, "slot_hole_count": 0.2}
    weighted_sum = sum(field_confidence.get(k, 0.9) * w for k, w in weights.items())
    overall_confidence = round(weighted_sum, 3)

    return {
        "drawing_id": parsing["drawing_id"],
        "revision": parsing.get("revision"),
        "material_code": material_code,
        "thickness_mm": thickness_mm,
        "profile_type": parsing.get("profile_type", "C_CHANNEL"),
        "product_length_mm": length_mm,
        "round_hole_count": round_hole_count,
        "slot_hole_count": slot_hole_count,
        "hole_pitch_mm": parsing.get("hole_pitch_mm", 0.0),
        "weld_length_mm": weld_length_mm,
        "tolerance_grade": parsing.get("tolerance_grade"),
        "order_qty": order_qty,
        "urgency_level": parsing.get("urgency_level", "NORMAL"),
        "unit_material_price_krw_per_kg": MATERIAL_UNIT_PRICE_KRW_PER_KG.get(material_code, 1500.0),
        "derived": derived,
        "field_confidence": field_confidence,
        "overall_confidence": overall_confidence,
        "formula_registry_version": "v1",
    }
