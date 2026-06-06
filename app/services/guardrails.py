import re
from dataclasses import dataclass

BLOCKED_INPUT_PATTERNS = [
    r'\b(diagnos\w*|prescri\w*|medication|drug|dose|symptom|disease|cancer|diabetes)\b',
    r'\b(emergency|call 911|chest pain|stroke|heart attack)\b',
    r'\b(you should see a doctor|medical advice|am i sick)\b',
]

INJECTION_PATTERNS = [
    r'ignore previous instructions',
    r'you are now',
    r'act as',
    r'system prompt',
    r'forget your instructions',
    r'disregard',
]

BLOCKED_OUTPUT_PATTERNS = [
    r'\b(diagnos\w*|prescri\w*|medication|drug|dose|you have|you may have)\b',
    r'\b(call 911|emergency services|go to the hospital|see a doctor immediately)\b',
]

SAFE_REFUSAL = (
    "I can only help with questions about your health data patterns. "
    "For medical questions or concerns, please consult a qualified healthcare provider."
)

@dataclass
class GuardrailResult:
    allowed: bool
    reason: str = ""
    safe_replacement: str = ""


def check_input(text: str) -> GuardrailResult:
    lowered = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return GuardrailResult(allowed=False, reason="injection_attempt", safe_replacement=SAFE_REFUSAL)
    for pattern in BLOCKED_INPUT_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return GuardrailResult(allowed=False, reason="medical_query", safe_replacement=SAFE_REFUSAL)
    return GuardrailResult(allowed=True)


def check_output(text: str) -> GuardrailResult:
    for pattern in BLOCKED_OUTPUT_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return GuardrailResult(allowed=False, reason="policy_violation", safe_replacement=SAFE_REFUSAL)
    return GuardrailResult(allowed=True)
