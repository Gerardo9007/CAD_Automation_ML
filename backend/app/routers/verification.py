from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Drawing
from app.schemas import VerificationUpdate
from app.core.feature_engine import compute_feature_vector

router = APIRouter(prefix="/api/drawings", tags=["verification"])


@router.get("/{drawing_id}/verification")
def get_verification(drawing_id: str, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    return {
        "drawing_id": drawing_id,
        "stage": d.stage,
        "parsing": d.parsing_json,
        "vision": d.vision_json,
        "verification": d.verification_json,
    }


@router.post("/{drawing_id}/verification")
def submit_verification(drawing_id: str, body: VerificationUpdate, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")

    parsing = dict(d.parsing_json)
    corrections = {}
    if body.round_hole_count is not None and body.round_hole_count != parsing.get("round_holes"):
        corrections["round_holes"] = {"from": parsing.get("round_holes"), "to": body.round_hole_count}
        parsing["round_holes"] = body.round_hole_count
    if body.slot_hole_count is not None and body.slot_hole_count != parsing.get("slot_holes"):
        corrections["slot_holes"] = {"from": parsing.get("slot_holes"), "to": body.slot_hole_count}
        parsing["slot_holes"] = body.slot_hole_count

    d.verification_json = {
        "reviewer": body.reviewer,
        "note": body.note,
        "corrections": corrections,
    }
    d.parsing_json = parsing

    feature_vector = compute_feature_vector(parsing, d.vision_json)
    d.feature_json = feature_vector
    d.stage = "VERIFIED"

    db.commit()
    db.refresh(d)
    return {
        "drawing_id": drawing_id,
        "stage": d.stage,
        "verification": d.verification_json,
        "feature_vector": d.feature_json,
    }
