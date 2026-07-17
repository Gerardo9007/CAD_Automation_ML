from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Drawing
from app.schemas import ApprovalAction
from app.core.rule_engine import generate_bom

router = APIRouter(prefix="/api/drawings", tags=["bom"])


@router.get("/{drawing_id}/bom")
def get_bom(drawing_id: str, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    if not d.feature_json:
        raise HTTPException(409, "객체 검증(verification)이 먼저 완료되어야 합니다")

    if not d.bom_json:
        d.bom_json = generate_bom(d.feature_json)
        if d.stage == "VERIFIED":
            d.stage = "BOM_READY"
        db.commit()
        db.refresh(d)

    return {"drawing_id": drawing_id, "stage": d.stage, "bom": d.bom_json, "bom_approval": d.bom_approval}


@router.post("/{drawing_id}/bom/approve")
def approve_bom(drawing_id: str, body: ApprovalAction, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    if not d.bom_json:
        raise HTTPException(409, "BOM이 아직 생성되지 않았습니다")
    if body.decision not in ("APPROVE", "REJECT"):
        raise HTTPException(400, "decision must be APPROVE or REJECT")
    if body.decision == "REJECT" and not body.reason:
        raise HTTPException(400, "반려 사유(reason)는 필수입니다")

    d.bom_approval = "APPROVED" if body.decision == "APPROVE" else "REJECTED"
    if body.decision == "APPROVE":
        d.stage = "BOM_APPROVED"
    db.commit()
    db.refresh(d)
    return {"drawing_id": drawing_id, "stage": d.stage, "bom_approval": d.bom_approval}
