import re
from typing import Protocol, TypedDict, runtime_checkable

from app.config import get_settings

HF_MODEL_ID = "Qwen/Qwen3-8B"
HF_FALLBACK_MODEL_ID = "Qwen/Qwen3-4B-Instruct-2507"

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
        import asyncio
        import json

        from huggingface_hub import InferenceClient

        context_str = json.dumps(context, default=str)
        full_user_message = f"Health data context:\n{context_str}\n\nUser question: {user_message}"

        messages = [
            {"role": "system", "content": system_prompt + "\n/think"},
            {"role": "user", "content": full_user_message},
        ]

        client = InferenceClient(
            model=self.model_id,
            token=self.api_token or None,
            provider="auto",
        )

        try:
            response = await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: client.chat_completion(
                        messages=messages,
                        max_tokens=max_tokens,
                        temperature=0.6,
                        top_p=0.95,
                        extra_body={"top_k": 20},
                    ),
                ),
                timeout=30.0,
            )
        except asyncio.TimeoutError:
            raise RuntimeError(f"HF inference timed out after 30s (model: {self.model_id})")
        except Exception as e:
            if self.model_id != HF_FALLBACK_MODEL_ID:
                fallback = HuggingFaceProvider(model_id=HF_FALLBACK_MODEL_ID)
                return await fallback.generate(system_prompt, user_message, context, max_tokens)
            raise RuntimeError(f"HF inference error: {e}") from e

        raw_output = response.choices[0].message.content or ""
        tokens_used = getattr(response.usage, "total_tokens", 0) if response.usage else 0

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
            "nightly_brief": (
                "Today you logged 9,100 steps — above your 7-day average of 8,200. "
                "Your resting heart rate was 57 bpm. "
                "Sleep readiness looks good: aim for 7–8 hours tonight. "
                "Wind-down tip: avoid screens 30 min before bed. "
                "Based on: today's steps, HR, 7-day avg."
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
