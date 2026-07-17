"""Mock Vision AI (YOLOv8) / OCR layer (spec.md 3단계, dev-cad-parsing.md §5).

Real YOLO/OCR model training is out of scope for this PoC slice. This module
stands in for W_VISION: it produces a deterministic (seeded by drawing_id, so
re-running is reproducible) agreement/accuracy score and combines it with the
real parsing_confidence from cad_parser.py using the weighted-sum formula
described in dev-cad-parsing.md §5.3, so downstream stages (feature/rule/cost
engines) consume a realistic confidence signal instead of a constant.
"""
import hashlib
import random


def _seed_for(drawing_id: str) -> int:
    return int(hashlib.sha256(drawing_id.encode()).hexdigest()[:8], 16)


def run_vision_ocr(parsing_result: dict) -> dict:
    drawing_id = parsing_result["drawing_id"]
    rng = random.Random(_seed_for(drawing_id))

    has_warnings = len(parsing_result.get("warnings", [])) > 0
    lo, hi = (0.80, 0.95) if has_warnings else (0.92, 1.0)

    vision_agreement_rate = round(rng.uniform(lo, hi), 3)
    ocr_field_accuracy = round(rng.uniform(lo, hi), 3)

    field_confidence = {
        "material_code": round(rng.uniform(0.90, 0.99), 3),
        "thickness_mm": round(rng.uniform(0.88, 0.99), 3),
        "round_hole_count": round(rng.uniform(lo, 0.99), 3),
        "slot_hole_count": round(rng.uniform(lo, 0.99), 3),
    }

    conflicts = []
    # count-mismatch conflict simulation: small chance YOLO disagrees with parsing count
    if rng.random() < (0.35 if has_warnings else 0.1):
        delta = rng.choice([-1, 1])
        conflicts.append({
            "field": "round_hole_count",
            "parsing_value": parsing_result["round_holes"],
            "vision_value": parsing_result["round_holes"] + delta,
            "resolution": "parsing_value_prioritized",
        })
        field_confidence["round_hole_count"] = round(field_confidence["round_hole_count"] * 0.7, 3)

    parsing_confidence = parsing_result["parsing_confidence"]
    overall_confidence = round(
        0.5 * parsing_confidence + 0.3 * vision_agreement_rate + 0.2 * ocr_field_accuracy, 3
    )

    return {
        "vision_agreement_rate": vision_agreement_rate,
        "ocr_field_accuracy": ocr_field_accuracy,
        "field_confidence": field_confidence,
        "conflicts": conflicts,
        "overall_confidence": overall_confidence,
    }
