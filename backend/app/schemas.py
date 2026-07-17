from typing import Optional
from pydantic import BaseModel


class VerificationUpdate(BaseModel):
    round_hole_count: Optional[int] = None
    slot_hole_count: Optional[int] = None
    reviewer: str = "품질담당자"
    note: Optional[str] = None


class ApprovalAction(BaseModel):
    decision: str  # APPROVE | REJECT
    reviewer: str
    reason: Optional[str] = None


class FeedbackInput(BaseModel):
    actual_cost_krw: float
    actual_time_sec: float
    reporter: str = "생산담당자"
    retrain_reason: Optional[str] = None


class AgentQuery(BaseModel):
    query: str
    material_code: Optional[str] = None
    required_kg: Optional[float] = None
    role: str = "자재·구매 담당자"
