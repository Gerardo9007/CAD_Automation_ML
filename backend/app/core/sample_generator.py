"""Synthetic 잔넬(C-channel) DXF drawing generator.

No real customer drawings exist yet (per PoC scope decision), so this module
builds representative DXF files with ezdxf: a C_CHANNEL outline, round/slot
holes on dedicated layers, a title block with revision, and material/
thickness/tolerance text entities. These are parsed for real by
app/core/cad_parser.py -- nothing about hole counts is hardcoded downstream,
the parser discovers them from the DXF geometry.
"""
import os
import ezdxf

SAMPLE_SPECS = [
    {
        "drawing_id": "CH-2026-001",
        "revision": "R2",
        "material_code": "STS304",
        "thickness_mm": 1.6,
        "product_length_mm": 2400.0,
        "width_mm": 80.0,
        "round_holes": [(120.5 + i * 240, 40.0) for i in range(9)],
        "round_hole_radius_mm": 5.0,
        "slot_holes": [(300.0, 40.0), (2100.0, 40.0)],
        "slot_size_mm": (20.0, 8.0),
        "weld_marks": 0,
        "tolerance_grade": "IT12",
        "unmapped_layer": False,
    },
    {
        "drawing_id": "CH-2026-002",
        "revision": "R1",
        "material_code": "SPCC",
        "thickness_mm": 1.2,
        "product_length_mm": 1800.0,
        "width_mm": 60.0,
        "round_holes": [(150.0 + i * 200, 30.0) for i in range(7)],
        "round_hole_radius_mm": 4.0,
        "slot_holes": [(250.0, 30.0)],
        "slot_size_mm": (18.0, 7.0),
        "weld_marks": 1,
        "tolerance_grade": "IT13",
        "unmapped_layer": False,
    },
    {
        "drawing_id": "CH-2026-003",
        "revision": "R3",
        "material_code": "STS304",
        "thickness_mm": 2.0,
        "product_length_mm": 3000.0,
        "width_mm": 100.0,
        "round_holes": [(180.0 + i * 260, 50.0) for i in range(11)],
        "round_hole_radius_mm": 6.0,
        "slot_holes": [(320.0, 50.0), (1500.0, 50.0), (2680.0, 50.0)],
        "slot_size_mm": (24.0, 9.0),
        "weld_marks": 2,
        "tolerance_grade": "IT12",
        "unmapped_layer": True,  # exercises the UNMAPPED-layer / warnings path
    },
    {
        "drawing_id": "CH-2026-004",
        "revision": "R1",
        "material_code": "SGCC",
        "thickness_mm": 1.6,
        "product_length_mm": 1200.0,
        "width_mm": 50.0,
        "round_holes": [(100.0 + i * 220, 25.0) for i in range(4)],
        "round_hole_radius_mm": 4.5,
        "slot_holes": [],
        "slot_size_mm": (0.0, 0.0),
        "weld_marks": 0,
        "tolerance_grade": "IT14",
        "unmapped_layer": False,
    },
]

_LAYERS = [
    ("PRODUCT_OUTLINE", 7),
    ("HOLE_ROUND", 1),
    ("HOLE_SLOT", 3),
    ("CUT_LINE", 5),
    ("WELD_MARK", 6),
    ("DIMENSION", 2),
    ("MATERIAL_TEXT", 4),
    ("THICKNESS_TEXT", 4),
    ("TOLERANCE_TEXT", 4),
    ("TITLE_BLOCK", 8),
    ("NOTE", 9),
    ("CUSTOM_LAYER_7", 9),  # deliberately left unmapped for spec[unmapped_layer]
]


def _build_doc(spec):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # millimeters
    msp = doc.modelspace()

    for name, color in _LAYERS:
        if name not in doc.layers:
            doc.layers.add(name, color=color)

    length = spec["product_length_mm"]
    width = spec["width_mm"]

    # PRODUCT_OUTLINE: simple C-channel top-view outline
    msp.add_lwpolyline(
        [(0, 0), (length, 0), (length, width), (0, width)],
        close=True,
        dxfattribs={"layer": "PRODUCT_OUTLINE"},
    )

    # CUT_LINE at both ends
    msp.add_line((0, -5), (0, width + 5), dxfattribs={"layer": "CUT_LINE"})
    msp.add_line((length, -5), (length, width + 5), dxfattribs={"layer": "CUT_LINE"})

    # HOLE_ROUND: CIRCLE entities
    r = spec["round_hole_radius_mm"]
    for (x, y) in spec["round_holes"]:
        msp.add_circle((x, y), r, dxfattribs={"layer": "HOLE_ROUND"})

    # HOLE_SLOT: block + INSERT (exercises block_resolver)
    slot_w, slot_h = spec["slot_size_mm"]
    if spec["slot_holes"]:
        block_name = f"SLOT_HOLE_BLOCK_{spec['drawing_id']}"
        if block_name not in doc.blocks:
            blk = doc.blocks.new(name=block_name)
            hw, hh = slot_w / 2, slot_h / 2
            blk.add_lwpolyline(
                [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)],
                close=True,
                dxfattribs={"layer": "HOLE_SLOT"},
            )
        for (x, y) in spec["slot_holes"]:
            msp.add_blockref(block_name, (x, y), dxfattribs={"layer": "HOLE_SLOT"})

    # WELD_MARK
    for i in range(spec["weld_marks"]):
        wx = 100 + i * 300
        msp.add_line((wx, width), (wx + 40, width), dxfattribs={"layer": "WELD_MARK"})

    # DIMENSION (approximated as TEXT to keep parsing simple/robust)
    msp.add_text(
        f"{length:.1f}",
        height=10,
        dxfattribs={"layer": "DIMENSION", "insert": (length / 2, -20)},
    )

    # Attribute-style text entities the parser's text_attribute_parser matches by layer/regex
    msp.add_text(
        f"MATERIAL: {spec['material_code']}",
        height=8,
        dxfattribs={"layer": "MATERIAL_TEXT", "insert": (20, width + 20)},
    )
    msp.add_text(
        f"THICKNESS: {spec['thickness_mm']}mm",
        height=8,
        dxfattribs={"layer": "THICKNESS_TEXT", "insert": (20, width + 35)},
    )
    msp.add_text(
        f"TOLERANCE: {spec['tolerance_grade']}",
        height=8,
        dxfattribs={"layer": "TOLERANCE_TEXT", "insert": (20, width + 50)},
    )
    msp.add_text(
        "가공지시: 버 제거 필수",
        height=8,
        dxfattribs={"layer": "NOTE", "insert": (20, width + 65)},
    )
    msp.add_text(
        f"REV: {spec['revision']}",
        height=8,
        dxfattribs={"layer": "TITLE_BLOCK", "insert": (length - 150, -40)},
    )
    msp.add_text(
        f"DWG_NO: {spec['drawing_id']}",
        height=8,
        dxfattribs={"layer": "TITLE_BLOCK", "insert": (length - 150, -55)},
    )

    if spec["unmapped_layer"]:
        msp.add_text(
            "고객사 자체 표기",
            height=6,
            dxfattribs={"layer": "CUSTOM_LAYER_7", "insert": (length / 2, width / 2)},
        )

    return doc


def generate_samples(output_dir: str):
    os.makedirs(output_dir, exist_ok=True)
    written = []
    for spec in SAMPLE_SPECS:
        doc = _build_doc(spec)
        path = os.path.join(output_dir, f"{spec['drawing_id']}.dxf")
        doc.saveas(path)
        written.append({"drawing_id": spec["drawing_id"], "filename": os.path.basename(path), "path": path})
    return written


if __name__ == "__main__":
    backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out = os.path.join(backend_dir, "sample_data")
    result = generate_samples(out)
    for r in result:
        print(r["path"])
