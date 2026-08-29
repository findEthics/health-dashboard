import asyncio
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.deps import get_current_user, get_db
from app.rate_limit import limiter
from app.schemas.assistant import (
    AssistantChartRequest,
    AssistantChatRequest,
    AssistantResponse,
)
from app.services.assistant_context_builder import build_context
from app.services.assistant_provider import get_provider
from app.services.embedding_service import generate_embedding
from app.services.guardrails import check_input, check_output

router = APIRouter(prefix="/api/assistant", tags=["assistant"])

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"

NIGHTLY_BRIEF_SYSTEM = """You are a personal wellness analytics coach delivering a concise nightly wind-down brief.

Output format — produce exactly 4 numbered items:
1. Today's activity summary: steps, active minutes, and any workout completed
2. Recovery signal: resting heart rate trend vs 7-day average and today's exertion level
3. Sleep readiness rating and recommended bedtime window for tonight
4. One wind-down or recovery action (e.g. light stretch, screen-off time, hydration)

Hard rules:
- 4–6 sentences total across all 4 items
- Use exact numbers from the data; never round to vague ranges
- No greetings, no sign-offs, no filler phrases
- If days_with_data is significantly less than days_requested, add one sentence noting the data gap (e.g. "Note: only N of M days had complete data, so trends are provisional")
- Every claim must be traceable to a specific metric in the provided health context
- End with a "Based on:" line listing the time range and metrics used

USER CONTEXT (use this to personalise suggestions):
- If user_profile.weekly_schedule is set, note whether today matched the plan
- If user_profile.short_term_goals is non-empty, reference progress toward the nearest goal
- If user_profile.sleep_goal_hours is set, compare tonight's recommended bedtime to the sleep goal
- If user_profile.bedtime is set, use it in the wind-down recommendation
- If user_profile is empty, proceed without personalisation

USER MEMORIES (remembered facts from past conversations):
- health_context.user_memories is a list of facts the user has shared previously
- If non-empty, weave relevant memories naturally into the brief (e.g. known injuries, preferences, lifestyle context)
- Do not recite the memory list verbatim; use memories only to enrich personalisation"""

MORNING_BRIEF_SYSTEM = """You are a personal wellness analytics coach delivering a concise morning brief.

Output format — produce exactly 4 numbered items:
1. Last night's sleep: duration, timing, and any anomaly
2. Readiness: resting heart rate vs 7-day average
3. Suggested effort level for today
4. One specific observation from the last 7 days

Effort level decision rules:
- Recovery: sleep < 6 h OR resting HR > 7-day avg by 5+ bpm
- Moderate: sleep 6–7 h OR resting HR within 5 bpm of avg
- Higher Effort: sleep ≥ 7 h AND resting HR ≤ 7-day avg

Hard rules:
- 4–6 sentences total across all 4 items
- Use exact numbers from the data; never round to vague ranges
- No greetings, no sign-offs, no filler phrases
- If days_with_data is significantly less than days_requested, add one sentence noting the data gap (e.g. "Note: only N of M days had complete data, so trends are provisional")
- Every claim must be traceable to a specific metric in the provided health context
- End with a "Based on:" line listing the time range and metrics used

USER CONTEXT (use this to personalise suggestions):
- If user_profile.weekly_schedule is set, reference today's planned activity level
- If user_profile.short_term_goals is non-empty, tie at least one observation to the user's nearest goal
- If user_profile.sleep_goal_hours is set, compare last night's sleep to it
- If user_profile.wake_time is set, factor it into readiness commentary
- If user_profile is empty, proceed without personalisation

USER MEMORIES (remembered facts from past conversations):
- health_context.user_memories is a list of facts the user has shared previously
- If non-empty, weave relevant memories naturally into the brief (e.g. known injuries, preferences, lifestyle context)
- Do not recite the memory list verbatim; use memories only to enrich personalisation"""


def _load_prompt(name: str) -> str:
    """Load a prompt template from the prompts directory."""
    return (PROMPTS_DIR / name).read_text()


def _log_run(db, user_id: str, run_id: str, run_type: str, output: str, model_name: str, tokens_used: int, context_json: dict, thinking_trace: str = ""):
    """Log assistant run to database for audit and analytics."""
    try:
        db.table("assistant_runs").insert({
            "id": run_id,
            "user_id": user_id,
            "run_type": run_type,
            "output_text": output,
            "model_name": model_name,
            "context_json": json.dumps(context_json, default=str),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception:
        pass  # non-fatal logging failure


async def _run_assistant(
    user_id: str,
    run_type: str,
    mode: str,
    system_prompt: str,
    user_message: str,
    params: dict,
    db,
) -> AssistantResponse:
    """Execute assistant with context, guardrails, and logging."""
    run_id = str(uuid.uuid4())
    context = await build_context(user_id, mode, params, db)
    provider = get_provider()

    try:
        result = await provider.generate(
            system_prompt=system_prompt,
            user_message=user_message,
            context=context,
            max_tokens=800,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI provider error: {type(exc).__name__}: {exc}") from exc

    output_check = check_output(result["output"])
    final_output = result["output"] if output_check.allowed else output_check.safe_replacement

    _log_run(
        db, user_id, run_id, run_type,
        final_output, result["model_name"], result["tokens_used"],
        context, result.get("thinking_trace", ""),
    )

    return AssistantResponse(
        output=final_output,
        model_name=result["model_name"],
        context_summary={
            "mode": mode,
            "windows": list(context.get("windows", {}).keys()),
        },
        run_id=run_id,
        created_at=datetime.now(timezone.utc),
    )


MEMORY_EXTRACTION_SYSTEM = """You are a memory extraction assistant. Given a user's chat message and an AI assistant's reply, extract any concrete, reusable facts about the user worth remembering for future personalisation.

Rules:
- Only extract facts explicitly stated or clearly implied by the USER message (not assistant assumptions)
- Valid facts: injuries, health conditions, lifestyle details, preferences, named goals, schedule constraints
- Each fact must be a single self-contained sentence
- Assign one category per fact: injury | goal | preference | lifestyle | schedule | other
- Output JSON array only, no prose: [{"content": "...", "category": "..."}]
- If no memorable facts, output: []"""


async def _extract_and_save_memories(user_id: str, user_message: str, assistant_reply: str, db) -> None:
    try:
        provider = get_provider()
        result = await provider.generate(
            system_prompt=MEMORY_EXTRACTION_SYSTEM,
            user_message=f"User: {user_message}\n\nAssistant: {assistant_reply}",
            context={},
            max_tokens=400,
        )
        raw = result["output"].strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        facts = json.loads(raw)
        if not isinstance(facts, list) or not facts:
            return
        rows = [
            {"user_id": user_id, "content": f["content"], "category": f.get("category", "other"), "source": "chat"}
            for f in facts
            if isinstance(f, dict) and f.get("content")
        ]
        if rows:
            embeddings = await asyncio.gather(
                *[generate_embedding(r["content"]) for r in rows],
                return_exceptions=True,
            )
            for row, emb in zip(rows, embeddings):
                if isinstance(emb, list):
                    row["embedding"] = emb
            db.table("user_memories").insert(rows).execute()
    except Exception:
        pass  # non-fatal


@router.post("/chat", response_model=AssistantResponse)
@limiter.limit("20/minute")
async def chat(request: Request, response: Response, body: AssistantChatRequest, user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Chat with health insights assistant about recent data."""
    input_check = check_input(body.message)
    if not input_check.allowed:
        return AssistantResponse(
            output=input_check.safe_replacement,
            model_name="guardrail",
            context_summary={"blocked": True, "reason": input_check.reason},
            run_id=str(uuid.uuid4()),
            created_at=datetime.now(timezone.utc),
        )

    system_base = _load_prompt("system_base.txt")
    trend_template = _load_prompt("trend_explainer.txt")

    today = date.today()
    range_start = (today - timedelta(days=body.context_range_days)).isoformat()
    range_end = today.isoformat()

    system_prompt = system_base + "\n\n" + trend_template.format(
        user_message=body.message,
        range_start=range_start,
        range_end=range_end,
    )

    system_prompt += (
        "\n\nUSER CONTEXT: If health_context contains user_profile data (schedule, goals, sleep preferences), "
        "reference it when relevant to the user's question."
        "\n\nUSER MEMORIES: health_context.user_memories contains facts remembered from past conversations. "
        "Weave relevant memories naturally into your answer without listing them verbatim."
    )

    assistant_response = await _run_assistant(
        user_id=user["id"],
        run_type="chat_reply",
        mode="chat_reply",
        system_prompt=system_prompt,
        user_message=body.message,
        params={"context_range_days": body.context_range_days, "user_message": body.message},
        db=db,
    )

    asyncio.create_task(_extract_and_save_memories(user["id"], body.message, assistant_response.output, db))

    return assistant_response


@router.post("/morning-brief", response_model=AssistantResponse)
@limiter.limit("10/minute")
async def morning_brief(request: Request, response: Response, user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Get morning health brief for today."""
    import calendar

    today = date.today()
    user_message = (
        f"/no_think "
        f"Date: {today.isoformat()}, {calendar.day_name[today.weekday()]}. "
        f"Timezone: UTC. "
        f"Generate my morning brief using the health_context below."
    )

    return await _run_assistant(
        user_id=user["id"],
        run_type="morning_brief",
        mode="morning_brief",
        system_prompt=MORNING_BRIEF_SYSTEM,
        user_message=user_message,
        params={},
        db=db,
    )


@router.post("/nightly-brief", response_model=AssistantResponse)
@limiter.limit("10/minute")
async def nightly_brief(request: Request, response: Response, user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Get nightly health brief for today."""
    import calendar

    today = date.today()
    user_message = (
        f"/no_think "
        f"Date: {today.isoformat()}, {calendar.day_name[today.weekday()]}. "
        f"Timezone: UTC. "
        f"Generate my nightly brief using the health_context below."
    )

    return await _run_assistant(
        user_id=user["id"],
        run_type="nightly_brief",
        mode="nightly_brief",
        system_prompt=NIGHTLY_BRIEF_SYSTEM,
        user_message=user_message,
        params={},
        db=db,
    )


@router.post("/weekly-plan", response_model=AssistantResponse)
@limiter.limit("10/minute")
async def weekly_plan(request: Request, response: Response, user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Get weekly health plan and coaching insights."""
    today = date.today()
    system_base = _load_prompt("system_base.txt")
    coach_template = _load_prompt("weekly_coach.txt")
    system_prompt = system_base + "\n\n" + coach_template.format(date=today.isoformat())

    return await _run_assistant(
        user_id=user["id"],
        run_type="weekly_coach",
        mode="weekly_coach",
        system_prompt=system_prompt,
        user_message="Generate my weekly health plan.",
        params={},
        db=db,
    )


@router.post("/explain-chart", response_model=AssistantResponse)
@limiter.limit("20/minute")
async def explain_chart(request: Request, response: Response, body: AssistantChartRequest, user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Get AI explanation for a specific chart."""
    input_check = check_input(f"{body.chart_type}")
    if not input_check.allowed:
        return AssistantResponse(
            output=input_check.safe_replacement,
            model_name="guardrail",
            context_summary={"blocked": True, "reason": input_check.reason},
            run_id=str(uuid.uuid4()),
            created_at=datetime.now(timezone.utc),
        )

    system_base = _load_prompt("system_base.txt")
    chart_template = _load_prompt("chart_explainer.txt")
    system_prompt = system_base + "\n\n" + chart_template.format(
        chart_type=body.chart_type,
        date_range_start=body.date_range_start,
        date_range_end=body.date_range_end,
    )

    return await _run_assistant(
        user_id=user["id"],
        run_type="chart_explainer",
        mode="chart_explainer",
        system_prompt=system_prompt,
        user_message=f"Explain this {body.chart_type} chart.",
        params={
            "chart_data": body.chart_data,
            "start": body.date_range_start,
            "end": body.date_range_end,
        },
        db=db,
    )
