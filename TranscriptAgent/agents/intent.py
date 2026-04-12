from __future__ import annotations

import logging
from dataclasses import dataclass

from TranscriptAgent.llm.client import get_client, parse_json_response

logger = logging.getLogger(__name__)

VALID_INTENTS = {"conversational", "investigative", "correction"}

SYSTEM = """You are an intent classifier for a meeting intelligence assistant.

Classify the user's message into exactly one of:

- "conversational" — greetings, jokes, small talk, general questions not about meeting data
- "investigative" — questions about meetings, decisions, summaries, action items, people, topics discussed
- "correction" — the user is rejecting a previous answer and redirecting the search (e.g. "no that's wrong", "try looking here", "actually check the X folder")

Return ONLY a JSON object with:
- "intent": one of the three values above
- "reason": one sentence explaining why
- "hint": (only for correction) the topic, folder, or search direction the user is pointing to, or null

Examples:
{"intent": "conversational", "reason": "User is asking a joke, not about meeting data.", "hint": null}
{"intent": "investigative", "reason": "User is asking about a decision made in a meeting.", "hint": null}
{"intent": "correction", "reason": "User rejected the answer and redirected to architecture discussions.", "hint": "architecture discussions"}"""


@dataclass
class IntentResult:
    intent: str
    reason: str
    hint: str | None = None


def classify_intent(message: str, history: list[dict] | None = None) -> IntentResult:
    """Classify the intent of a user message.

    Args:
        message: The user's message.
        history: Optional recent conversation turns for context.

    Returns:
        IntentResult with intent, reason, and optional hint.
    """
    context = ""
    if history:
        recent = history[-3:]
        context = "\n\nRecent conversation:\n" + "\n".join(
            f"{t['role'].upper()}: {t['content'][:200]}" for t in recent
        )

    user = f"Classify this message:{context}\n\nUser: {message}"

    try:
        client = get_client()
        from TranscriptAgent.config import load_settings
        settings = load_settings()
        raw = client.complete(
            model=settings.model_chat,
            system=SYSTEM,
            user=user,
            max_tokens=256,
        )
        data = parse_json_response(raw)
        intent = data.get("intent", "investigative")
        if intent not in VALID_INTENTS:
            intent = "investigative"
        return IntentResult(
            intent=intent,
            reason=data.get("reason", ""),
            hint=data.get("hint"),
        )
    except Exception as exc:
        logger.warning("Intent classification failed (%s), defaulting to investigative.", exc)
        return IntentResult(intent="investigative", reason="classification failed, defaulting to investigative")
