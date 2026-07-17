import os
import shutil

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Drawing
from app.core.cad_parser import parse_dxf, ParsingError
from app.core.vision_mock import run_vision_ocr

router = APIRouter(prefix="/api/drawings", tags=["drawings"])

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE_DIR = os.path.join(BACKEND_DIR, "sample_data")
UPLOAD_DIR = os.path.join(BACKEND_DIR, "uploaded_data")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _summary(d: Drawing) -> dict:
    parsing = d.parsing_json or {}
    vision = d.vision_json or {}
    return {
        "drawing_id": d.drawing_id,
        "revision": d.revision,
        "filename": d.filename,
        "stage": d.stage,
        "material_code": parsing.get("material"),
        "thickness_mm": parsing.get("thickness_mm"),
        "order_qty": d.order_qty,
        "urgency_level": d.urgency_level,
        "parsing_confidence": parsing.get("parsing_confidence"),
        "overall_confidence_at_upload": vision.get("overall_confidence"),
        "warnings_count": len(parsing.get("warnings", [])),
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


@router.get("/samples")
def list_samples():
    if not os.path.isdir(SAMPLE_DIR):
        return []
    items = [
        {"drawing_id": os.path.splitext(f)[0], "filename": f}
        for f in os.listdir(SAMPLE_DIR) if f.lower().endswith(".dxf")
    ]
    return sorted(items, key=lambda i: i["drawing_id"])


@router.get("")
def list_drawings(db: Session = Depends(get_db)):
    rows = db.query(Drawing).order_by(Drawing.created_at.desc()).all()
    return [_summary(d) for d in rows]


@router.get("/{drawing_id}")
def get_drawing(drawing_id: str, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    return {
        "drawing_id": d.drawing_id,
        "revision": d.revision,
        "filename": d.filename,
        "stage": d.stage,
        "order_qty": d.order_qty,
        "urgency_level": d.urgency_level,
        "parsing": d.parsing_json,
        "vision": d.vision_json,
        "verification": d.verification_json,
        "feature_vector": d.feature_json,
        "bom": d.bom_json,
        "bom_approval": d.bom_approval,
        "quote": d.quote_json,
        "quote_approval": d.quote_approval,
        "feedback": d.feedback_json,
    }


def _ingest(path: str, filename: str, drawing_id: str, order_qty: int, urgency_level: str, db: Session):
    try:
        parsing = parse_dxf(path, drawing_id, order_qty=order_qty, urgency_level=urgency_level)
    except ParsingError as exc:
        raise HTTPException(422, f"CAD parsing 실패 [{exc.code}]: {exc.message}")

    vision = run_vision_ocr(parsing)

    existing = db.get(Drawing, drawing_id)
    if existing:
        db.delete(existing)
        db.flush()

    row = Drawing(
        drawing_id=drawing_id,
        revision=parsing.get("revision", "R1"),
        filename=filename,
        source_format="DXF",
        order_qty=order_qty,
        urgency_level=urgency_level,
        stage="UPLOADED",
        parsing_json=parsing,
        vision_json=vision,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/upload-sample")
def upload_sample(
    sample_drawing_id: str = Form(...),
    order_qty: int = Form(500),
    urgency_level: str = Form("NORMAL"),
    db: Session = Depends(get_db),
):
    src = os.path.join(SAMPLE_DIR, f"{sample_drawing_id}.dxf")
    if not os.path.isfile(src):
        raise HTTPException(404, "sample drawing not found")
    row = _ingest(src, f"{sample_drawing_id}.dxf", sample_drawing_id, order_qty, urgency_level, db)
    return _summary(row)


@router.post("/upload")
async def upload_drawing(
    file: UploadFile = File(...),
    drawing_id: str = Form(...),
    order_qty: int = Form(500),
    urgency_level: str = Form("NORMAL"),
    db: Session = Depends(get_db),
):
    if not file.filename.lower().endswith((".dxf",)):
        raise HTTPException(400, "이 PoC 슬라이스는 DXF만 지원합니다 (DWG는 ODA 변환 단계 미구현)")
    dest = os.path.join(UPLOAD_DIR, f"{drawing_id}.dxf")
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    row = _ingest(dest, file.filename, drawing_id, order_qty, urgency_level, db)
    return _summary(row)
