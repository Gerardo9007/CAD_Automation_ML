from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Drawing
from app.schemas import FeedbackInput

router = APIRouter(prefix="/api/drawings", tags=["feedback"])


@router.get("/{drawing_id}/feedback")
def get_feedback(drawing_id: str, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    return {"drawing_id": drawing_id, "stage": d.stage, "feedback": d.feedback_json}


@router.post("/{drawing_id}/feedback")
def submit_feedback(drawing_id: str, body: FeedbackInput, db: Session = Depends(get_db)):
    d = db.get(Drawing, drawing_id)
    if not d:
        raise HTTPException(404, "drawing not found")
    if d.quote_approval != "APPROVED":
        raise HTTPException(409, "승인된 견적 건에 한해 실적 입력이 가능합니다")

    estimated_cost = d.quote_json["final_estimate_krw"]
    estimated_time = (
        d.feature_json["derived"]["cut_time_sec"]
        + d.feature_json["derived"]["weld_time_sec"]
        + d.feature_json["derived"]["inspection_time_sec"]
    )

    cost_variance_pct = (body.actual_cost_krw - estimated_cost) / estimated_cost * 100 if estimated_cost else 0.0
    time_variance_pct = (body.actual_time_sec - estimated_time) / estimated_time * 100 if estimated_time else 0.0
    retrain_flag = abs(cost_variance_pct) > 10 or abs(time_variance_pct) > 10

    d.feedback_json = {
        "reporter": body.reporter,
        "estimated_cost_krw": estimated_cost,
        "actual_cost_krw": body.actual_cost_krw,
        "cost_variance_pct": round(cost_variance_pct, 2),
        "estimated_time_sec": round(estimated_time, 1),
        "actual_time_sec": body.actual_time_sec,
        "time_variance_pct": round(time_variance_pct, 2),
        "retrain_flag": retrain_flag,
        "retrain_reason": body.retrain_reason or ("오차 10% 초과" if retrain_flag else None),
    }
    d.stage = "FEEDBACK_DONE"
    db.commit()
    db.refresh(d)
    return {"drawing_id": drawing_id, "stage": d.stage, "feedback": d.feedback_json}
