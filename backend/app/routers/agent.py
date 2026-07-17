from fastapi import APIRouter

from app.schemas import AgentQuery
from app.core.agent_mock import answer_query

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/query")
def query_agent(body: AgentQuery):
    return answer_query(body.query, body.material_code, body.required_kg)
