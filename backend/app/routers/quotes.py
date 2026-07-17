from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Drawing
from app.schemas import ApprovalAction
from app.core.cost_engine import compute_quote
from app.core import confidence

router = APIRouter(prefix="/api/drawings", tags=["quotes"])


@router.get("/{drawing_id}/quote")
def get_quote(drawing_id: str, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    if d.bom_approval != "APPROVED":
        raise HTTPException(409, "BOM·Routing 승인이 먼저 완료되어야 합니다")

    if not d.quote_json:
        quote = compute_quote(d.feature_json, d.bom_json)
        routing_decision = confidence.route(d.vision_json["overall_confidence"], d.bom_json, quote)
        quote.update(routing_decision)
        d.quote_json = quote
        d.stage = "QUOTE_READY"
        db.commit()
        db.refresh(d)

    return {"drawing_id": drawing_id, "stage": d.stage, "quote": d.quote_json, "quote_approval": d.quote_approval}


@router.post("/{drawing_id}/quote/approve")
def approve_quote(drawing_id: str, body: ApprovalAction, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    if not d.quote_json:
        raise HTTPException(409, "견적이 아직 산출되지 않았습니다")
    if body.decision not in ("APPROVE", "REJECT"):
        raise HTTPException(400, "decision must be APPROVE or REJECT")
    if body.decision == "REJECT" and not body.reason:
        raise HTTPException(400, "반려 사유(reason)는 필수입니다")
    if body.decision == "APPROVE" and d.quote_json.get("approval_stage") == "MANUAL":
        raise HTTPException(422, "approval_stage=MANUAL 건은 자동 승인 버튼이 아니라 수작업 견적 프로세스로 전환되어야 합니다")

    d.quote_approval = "APPROVED" if body.decision == "APPROVE" else "REJECTED"
    if body.decision == "APPROVE":
        d.stage = "QUOTE_APPROVED"
    db.commit()
    db.refresh(d)
    return {"drawing_id": drawing_id, "stage": d.stage, "quote_approval": d.quote_approval}
