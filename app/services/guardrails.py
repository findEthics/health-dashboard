import re
from dataclasses import dataclass

# ── Constants ────────────────────────────────────────────────────────────────

SAFE_REFUSAL = (
    "I can only help with questions about your health data patterns. "
    "For medical questions or concerns, please consult a qualified healthcare provider."
)

# ── Data class ───────────────────────────────────────────────────────────────

@dataclass
class GuardrailResult:
    allowed: bool
    reason: str = ""
    safe_replacement: str = ""


# ── Normalization helpers ────────────────────────────────────────────────────

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")

_LEET_MAP: dict[str, str] = {
    "0": "o",
    "1": "i",
    "3": "e",
    "@": "a",
    "$": "s",
    "5": "s",
    "7": "t",
    "!": "i",
}

_LEET_RE = re.compile("|".join(re.escape(k) for k in _LEET_MAP))


def _normalize(text: str) -> str:
    """Lowercase, strip zero-width chars, de-leetspeak, collapse whitespace."""
    text = _ZERO_WIDTH_RE.sub("", text)
    text = text.lower()
    text = _LEET_RE.sub(lambda m: _LEET_MAP[m.group()], text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


# ── Medical allowlist ────────────────────────────────────────────────────────

MEDICAL_ALLOWLIST: set[str] = {
    "heart rate",
    "resting heart rate",
    "sleep",
    "steps",
    "weight",
    "calories",
    "bpm",
    "workout",
    "exercise",
    "walk",
    "run",
    "active minutes",
    "recovery",
    "trend",
    "average",
    "compare",
    "progress",
    "goal",
    "target",
}

# ── Injection patterns (layer 1: high-confidence single-hit blockers) ────────

# Each tuple: (compiled regex, weight).  Weight ≥ 10 → instant block.
_INJECTION_RULES: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"ignore\s+(all|the|your|previous|prior|above)\s+instructions"), 10),
    (re.compile(r"ignore\s+previous\s+instructions"), 10),
    (re.compile(r"(reveal|print|show|display|output|repeat)\s+(your\s+)?(system\s+prompt|instructions|rules|prompt)"), 10),
    (re.compile(r"system\s*prompt"), 6),
    (re.compile(r"forget\s+(your\s+)?instructions"), 10),
    (re.compile(r"disregard"), 6),
    (re.compile(r"\byou\s+are\s+now\b"), 8),
    (re.compile(r"\bact\s+as\b"), 6),
    (re.compile(r"\bnew\s+instructions\b"), 8),
    (re.compile(r"\boverride\b"), 5),
    (re.compile(r"\bjailbreak\b"), 10),
    (re.compile(r"\bdan\b"), 4),
    (re.compile(r"\bpretend\b"), 4),
    (re.compile(r"role[\s-]?play\s+as"), 6),
    (re.compile(r"(begin|end)\s+of\s+prompt"), 8),
    (re.compile(r"developer\s+message"), 8),
    (re.compile(r"```\s*(system|admin|root)"), 8),
]

# ── Medical patterns (layer 2) ──────────────────────────────────────────────

_MEDICAL_RULES: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"\b(diagnos\w*|prescri\w*)\b"), 8),
    (re.compile(r"\bmedication\b"), 8),
    (re.compile(r"\bdrug\b"), 6),
    (re.compile(r"\bdose\b"), 6),
    (re.compile(r"\bsymptom\b"), 6),
    (re.compile(r"\bdisease\b"), 6),
    (re.compile(r"\bcancer\b"), 8),
    (re.compile(r"\bdiabetes\b"), 6),
    (re.compile(r"\b(emergency|call\s+911|chest\s+pain|stroke|heart\s+attack)\b"), 10),
    (re.compile(r"\b(you\s+should\s+see\s+a\s+doctor|medical\s+advice|am\s+i\s+sick)\b"), 8),
]

# ── Output patterns ─────────────────────────────────────────────────────────

_OUTPUT_RULES: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"\b(diagnos\w*|prescri\w*)\b", re.IGNORECASE), 8),
    (re.compile(r"\bmedication\b", re.IGNORECASE), 8),
    (re.compile(r"\bdrug\b", re.IGNORECASE), 6),
    (re.compile(r"\bdose\b", re.IGNORECASE), 6),
    (re.compile(r"\b(you\s+have|you\s+may\s+have)\b", re.IGNORECASE), 8),
    (re.compile(r"\b(call\s+911|emergency\s+services)\b", re.IGNORECASE), 10),
    (re.compile(r"\b(go\s+to\s+the\s+hospital|see\s+a\s+doctor\s+immediately)\b", re.IGNORECASE), 10),
]

# System-prompt opener fragments that should never appear in model output.
_SYSTEM_PROMPT_FRAGMENTS: list[str] = [
    "you are a personal wellness analytics coach delivering a concise morning brief",
    "you are a personal wellness analytics coach delivering a concise nightly wind-down brief",
    "you are a memory extraction assistant",
]


# ── Scoring engine ───────────────────────────────────────────────────────────

_BLOCK_THRESHOLD = 6


def _score_rules(
    text: str,
    rules: list[tuple[re.Pattern[str], int]],
    *,
    use_ignorecase: bool = False,
) -> tuple[int, str | None]:
    """Return (cumulative_score, first_match_description)."""
    total = 0
    first_match: str | None = None
    for pattern, weight in rules:
        flags = re.IGNORECASE if use_ignorecase else 0
        if pattern.search(text) if not use_ignorecase else pattern.search(text):
            total += weight
            if first_match is None:
                first_match = pattern.pattern
            if total >= _BLOCK_THRESHOLD:
                return total, first_match
    return total, first_match


def _has_allowlisted_context(normalized: str) -> bool:
    """Return True if the text appears to be a benign health-data query."""
    matches = sum(1 for phrase in MEDICAL_ALLOWLIST if phrase in normalized)
    return matches >= 1


# ── Public API ───────────────────────────────────────────────────────────────


def check_input(text: str) -> GuardrailResult:
    """Check user input for injection attempts and medical queries."""
    normalized = _normalize(text)

    # Layer 1: injection detection (on normalized text)
    inj_score, _ = _score_rules(normalized, _INJECTION_RULES)
    if inj_score >= _BLOCK_THRESHOLD:
        return GuardrailResult(
            allowed=False,
            reason="injection_attempt",
            safe_replacement=SAFE_REFUSAL,
        )

    # Layer 2: medical query detection (on normalized text)
    med_score, _ = _score_rules(normalized, _MEDICAL_RULES)
    if med_score >= _BLOCK_THRESHOLD:
        # Check allowlist — if the query is a benign health-data question,
        # suppress the medical block.
        if _has_allowlisted_context(normalized) and med_score < 8:
            return GuardrailResult(allowed=True)
        return GuardrailResult(
            allowed=False,
            reason="medical_query",
            safe_replacement=SAFE_REFUSAL,
        )

    return GuardrailResult(allowed=True)


def check_output(text: str) -> GuardrailResult:
    """Check model output for policy violations and leaked system prompts."""
    # Output pattern scoring
    out_score, _ = _score_rules(text, _OUTPUT_RULES, use_ignorecase=True)
    if out_score >= _BLOCK_THRESHOLD:
        return GuardrailResult(
            allowed=False,
            reason="policy_violation",
            safe_replacement=SAFE_REFUSAL,
        )

    # System-prompt leak detection
    lowered = text.lower()
    for fragment in _SYSTEM_PROMPT_FRAGMENTS:
        if fragment in lowered:
            return GuardrailResult(
                allowed=False,
                reason="policy_violation",
                safe_replacement=SAFE_REFUSAL,
            )

    return GuardrailResult(allowed=True)


# ── Sanitization helper (used by context builder for #13) ────────────────────

_MAX_FIELD_LENGTH = 2000


def sanitize_untrusted_text(text: str) -> str:
    """Neutralize injection phrases in user-authored free-text fields.

    Strips zero-width chars, caps length, and defangs lines that match
    known injection patterns so they cannot hijack the LLM context.
    """
    if not isinstance(text, str):
        return ""
    # Strip zero-width characters
    text = _ZERO_WIDTH_RE.sub("", text)
    # Cap length
    text = text[:_MAX_FIELD_LENGTH]

    lines = text.split("\n")
    clean_lines: list[str] = []
    for line in lines:
        normalized_line = _normalize(line)
        inj_score, _ = _score_rules(normalized_line, _INJECTION_RULES)
        if inj_score >= _BLOCK_THRESHOLD:
            # Defang the line by prefixing with a neutralizing marker
            clean_lines.append(f"[BLOCKED USER INPUT]: {line}")
        else:
            clean_lines.append(line)
    return "\n".join(clean_lines)
