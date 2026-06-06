import re
import httpx
from typing import TypedDict, Protocol, runtime_checkable
from app.config import get_settings

HF_MODEL_ID = "Qwen/Qwen3-4B-Thinking-2507"
HF_FALLBACK_MODEL_ID = "microsoft/Phi-4-mini-reasoning"
HF_API_BASE = "https://api-inference.huggingface.co/models"

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class AssistantResponse(TypedDict):
    output: str
    model_name: str
    tokens_used: int
    thinking_trace: str


@runtime_checkable
class AssistantProvider(Protocol):
    async def generate(
        self,
        system_prompt: str,
        user_message: str,
        context: dict,
        max_tokens: int = 800,
    ) -> AssistantResponse: ...


class HuggingFaceProvider:
    def __init__(self, model_id: str = HF_MODEL_ID):
        self.model_id = model_id
        settings = get_settings()
        self.api_token = settings.hf_api_token

    async def generate(
        self,
        system_prompt: str,
        user_message: str,
        context: dict,
        max_tokens: int = 800,
    ) -> AssistantResponse:
        import json
        context_str = json.dumps(context, default=str)
        full_user_message = f"Health data context:\n{context_str}\n\nUser question: {user_message}"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": full_user_message},
        ]

        payload = {
            "model": self.model_id,
            "messages": messages,
            "max_tokens": max_tokens,
            "stream": False,
        }

        headers = {"Authorization": f"Bearer {self.api_token}"}
        url = "https://api-inference.huggingface.co/v1/chat/completions"

        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
            except httpx.HTTPStatusError as e:
                # Try fallback model
                if self.model_id != HF_FALLBACK_MODEL_ID:
                    fallback = HuggingFaceProvider(model_id=HF_FALLBACK_MODEL_ID)
                    return await fallback.generate(system_prompt, user_message, context, max_tokens)
                raise RuntimeError(f"HF API error: {e.response.status_code}") from e

        raw_output = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        tokens_used = usage.get("total_tokens", 0)

        # Extract and strip thinking trace
        think_match = _THINK_RE.search(raw_output)
        thinking_trace = think_match.group(0) if think_match else ""
        clean_output = _THINK_RE.sub("", raw_output).strip()

        return AssistantResponse(
            output=clean_output,
            model_name=self.model_id,
            tokens_used=tokens_used,
            thinking_trace=thinking_trace,
        )


class MockProvider:
    """Deterministic responses for testing and CI."""

    async def generate(
        self,
        system_prompt: str,
        user_message: str,
        context: dict,
        max_tokens: int = 800,
    ) -> AssistantResponse:
        mode = context.get("mode", "chat_reply")
        responses = {
            "morning_brief": (
                "Last night you slept 7.2 hours (23:15 – 06:27). "
                "Your resting heart rate is 56 bpm, 2 bpm below your 7-day average of 58. "
                "Suggested effort level: moderate. "
                "Over the last 7 days your average steps were 8,200 — up 5% vs the prior week. "
                "Based on: sleep 2026-06-05, HR 7-day avg, steps 7-day avg."
            ),
            "weekly_coach": (
                "**Strengths:** Steps consistently above 8k (avg 8,200). Sleep duration stable at 7.2h avg. "
                "**Gaps:** Workout frequency dropped to 3 sessions vs target 4. Resting HR slightly elevated mid-week. "
                "**Next steps:** Add one workout session. Review Wednesday sleep quality. "
                "Based on: 14-day steps, sleep, HR, workouts."
            ),
            "chart_explainer": (
                "The trend shows a gradual increase over the period. "
                "A notable peak occurred mid-range. "
                "This may correlate with increased activity levels. "
                "Based on: provided chart data."
            ),
        }
        output = responses.get(mode, f"Mock response for: {user_message[:50]}. Based on: mock context.")
        return AssistantResponse(
            output=output,
            model_name="mock",
            tokens_used=0,
            thinking_trace="",
        )


def get_provider() -> AssistantProvider:
    settings = get_settings()
    provider_name = settings.assistant_provider.lower()
    if provider_name == "mock":
        return MockProvider()
    return HuggingFaceProvider()
