"""Real DXF parsing with ezdxf (spec.md 2단계 / dev-cad-parsing.md).

Implements a thin slice of the pipeline described in dev-cad-parsing.md:
ingest -> extract -> normalize -> dedup -> serialize, producing the JSON
contract from dev-cad-parsing.md §5.1. DWG->DXF conversion (ODA File
Converter) and Vision/OCR are out of scope for this PoC slice -- DXF is
read directly and Vision/OCR is mocked in vision_mock.py.
"""
import re
from collections import defaultdict

import ezdxf

STANDARD_LAYERS = {
    "PRODUCT_OUTLINE",
    "HOLE_ROUND",
    "HOLE_SLOT",
    "CUT_LINE",
    "WELD_MARK",
    "DIMENSION",
    "MATERIAL_TEXT",
    "THICKNESS_TEXT",
    "TOLERANCE_TEXT",
    "TITLE_BLOCK",
    "NOTE",
}

DEDUP_TOLERANCE_MM = 0.5


class ParsingError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _dedup_round_holes(holes):
    """geometry_dedup.py equivalent: merge holes within tolerance (same center+radius)."""
    unique = []
    for h in holes:
        merged = False
        for u in unique:
            if (
                abs(u["center_mm"][0] - h["center_mm"][0]) <= DEDUP_TOLERANCE_MM
                and abs(u["center_mm"][1] - h["center_mm"][1]) <= DEDUP_TOLERANCE_MM
                and abs(u["radius_mm"] - h["radius_mm"]) <= DEDUP_TOLERANCE_MM
            ):
                merged = True
                break
        if not merged:
            unique.append(h)
    return unique


def parse_dxf(path: str, drawing_id: str, order_qty: int = 1, urgency_level: str = "NORMAL"):
    warnings = []

    try:
        doc = ezdxf.readfile(path)
    except (IOError, ezdxf.DXFStructureError) as exc:
        raise ParsingError("E-DWG-CONV-001", f"DXF read failed: {exc}")

    insunits = doc.header.get("$INSUNITS", 0)
    unit_normalized = insunits == 4  # 4 == millimeters
    if not unit_normalized:
        warnings.append({
            "code": "E-UNIT-NONMM-001",
            "message": f"$INSUNITS={insunits}, expected millimeters(4) -- values not auto-converted in this PoC slice",
        })

    msp = doc.modelspace()

    entities = []
    round_holes_raw = []
    slot_holes = []
    material_code = None
    thickness_mm = None
    tolerance_grade = None
    revision = None
    outline_points = []
    weld_count = 0
    weld_length_mm = 0.0
    seen_layers = set()

    for e in msp:
        layer = e.dxf.layer
        seen_layers.add(layer)

        if e.dxftype() == "LWPOLYLINE" and layer == "PRODUCT_OUTLINE":
            outline_points.extend(e.get_points("xy"))

        elif e.dxftype() == "CIRCLE" and layer == "HOLE_ROUND":
            cx, cy = e.dxf.center.x, e.dxf.center.y
            round_holes_raw.append({
                "type": "ROUND_HOLE",
                "center_mm": [round(cx, 2), round(cy, 2)],
                "radius_mm": round(e.dxf.radius, 2),
                "layer": layer,
                "confidence": 1.0,
                "source": "PARSING",
            })

        elif e.dxftype() == "INSERT" and layer == "HOLE_SLOT":
            # block_resolver.py equivalent: resolve block extents for slot dimensions
            block = doc.blocks.get(e.dxf.name)
            slot_w, slot_h = 0.0, 0.0
            for be in block:
                if be.dxftype() == "LWPOLYLINE":
                    pts = list(be.get_points("xy"))
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    slot_w = max(xs) - min(xs)
                    slot_h = max(ys) - min(ys)
            ip = e.dxf.insert
            slot_holes.append({
                "type": "SLOT_HOLE",
                "center_mm": [round(ip.x, 2), round(ip.y, 2)],
                "length_mm": round(slot_w, 2),
                "width_mm": round(slot_h, 2),
                "layer": layer,
                "confidence": 1.0,
                "source": "PARSING",
            })

        elif e.dxftype() == "LINE" and layer == "WELD_MARK":
            weld_count += 1
            p1, p2 = e.dxf.start, e.dxf.end
            weld_length_mm += ((p2.x - p1.x) ** 2 + (p2.y - p1.y) ** 2) ** 0.5

        elif e.dxftype() == "TEXT":
            text = e.dxf.text
            if layer == "MATERIAL_TEXT":
                m = re.search(r"MATERIAL:\s*(\S+)", text)
                if m:
                    material_code = m.group(1)
            elif layer == "THICKNESS_TEXT":
                m = re.search(r"THICKNESS:\s*([\d.]+)mm", text)
                if m:
                    thickness_mm = float(m.group(1))
            elif layer == "TOLERANCE_TEXT":
                m = re.search(r"TOLERANCE:\s*(\S+)", text)
                if m:
                    tolerance_grade = m.group(1)
            elif layer == "TITLE_BLOCK":
                m = re.search(r"REV:\s*(\S+)", text)
                if m:
                    revision = m.group(1)
            elif layer not in STANDARD_LAYERS:
                warnings.append({
                    "code": "E-LAYER-UNMAPPED-002",
                    "layer_name": layer,
                    "message": f"표준 Layer 매핑 실패: '{layer}'",
                })

    if not outline_points:
        raise ParsingError("E-GEOM-OUTLINE-001", "PRODUCT_OUTLINE geometry not found")

    xs = [p[0] for p in outline_points]
    ys = [p[1] for p in outline_points]
    product_length_mm = round(max(xs) - min(xs), 1)
    product_width_mm = round(max(ys) - min(ys), 1)

    round_holes = _dedup_round_holes(round_holes_raw)
    entities.extend(round_holes)
    entities.extend(slot_holes)

    # hole_pitch_mm: mean spacing between consecutive round holes sorted by x
    hole_pitch_mm = 0.0
    if len(round_holes) >= 2:
        xs_sorted = sorted(h["center_mm"][0] for h in round_holes)
        diffs = [b - a for a, b in zip(xs_sorted, xs_sorted[1:])]
        hole_pitch_mm = round(sum(diffs) / len(diffs), 1)

    for field, val in (("material_code", material_code), ("thickness_mm", thickness_mm)):
        if val is None:
            warnings.append({
                "code": "E-FIELD-MISSING-003",
                "message": f"필수 필드 추출 실패: {field}",
            })

    n_warnings = len(warnings)
    parsing_confidence = max(0.5, 1.0 - 0.08 * n_warnings)

    result = {
        "drawing_id": drawing_id,
        "revision": revision or "R1",
        "material": material_code,
        "thickness_mm": thickness_mm,
        "product_length_mm": product_length_mm,
        "product_width_mm": product_width_mm,
        "round_holes": len(round_holes),
        "slot_holes": len(slot_holes),
        "hole_pitch_mm": hole_pitch_mm,
        "weld_mark_count": weld_count,
        "weld_length_mm": round(weld_length_mm, 1),
        "tolerance_grade": tolerance_grade,
        "profile_type": "C_CHANNEL",
        "order_qty": order_qty,
        "urgency_level": urgency_level,
        "source_format": "DXF",
        "unit_normalized": unit_normalized,
        "entities": entities,
        "warnings": warnings,
        "parsing_confidence": round(parsing_confidence, 3),
        "layers_seen": sorted(seen_layers),
    }
    return result
