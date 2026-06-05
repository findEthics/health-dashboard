from fastapi import APIRouter, Depends
from datetime import datetime, timezone
import uuid
from app.api.deps import get_current_user
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChartRequest,
    AssistantResponse,
)

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


def _stub_response(message: str) -> AssistantResponse:
    """Generate a stub response for phase 1."""
    return AssistantResponse(
        output=message,
        model_name="stub",
        context_summary={"note": "Assistant not yet configured"},
        run_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc),
    )


@router.post("/chat", response_model=AssistantResponse)
async def chat(body: AssistantChatRequest, user: dict = Depends(get_current_user)):
    """Chat with health insights assistant."""
    return _stub_response("Assistant coming soon in Phase 4.")


@router.post("/morning-brief", response_model=AssistantResponse)
async def morning_brief(user: dict = Depends(get_current_user)):
    """Get morning health brief."""
    return _stub_response("Morning brief coming soon.")


@router.post("/weekly-plan", response_model=AssistantResponse)
async def weekly_plan(user: dict = Depends(get_current_user)):
    """Get weekly health plan."""
    return _stub_response("Weekly plan coming soon.")


@router.post("/explain-chart", response_model=AssistantResponse)
async def explain_chart(body: AssistantChartRequest, user: dict = Depends(get_current_user)):
    """Get explanation for a chart."""
    return _stub_response("Chart explanation coming soon.")
