from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from TranscriptAgent.agents.intent import classify_intent, IntentResult


# ── Helpers ───────────────────────────────────────────────────────────────────

def mock_llm(response: str):
    """Patch get_client to return a mock that returns response."""
    client = MagicMock()
    client.complete.return_value = response
    return patch("TranscriptAgent.agents.intent.get_client", return_value=client)


# ── Conversational ────────────────────────────────────────────────────────────

def test_greeting_is_conversational():
    with mock_llm('{"intent": "conversational", "reason": "greeting"}'):
        result = classify_intent("Hello, how are you?")
    assert result.intent == "conversational"


def test_joke_is_conversational():
    with mock_llm('{"intent": "conversational", "reason": "joke request"}'):
        result = classify_intent("Tell me a joke")
    assert result.intent == "conversational"


def test_chitchat_is_conversational():
    with mock_llm('{"intent": "conversational", "reason": "chitchat"}'):
        result = classify_intent("What do you think about the weather?")
    assert result.intent == "conversational"


# ── Investigative ─────────────────────────────────────────────────────────────

def test_meeting_question_is_investigative():
    with mock_llm('{"intent": "investigative", "reason": "asking about meeting content"}'):
        result = classify_intent("What did we decide about LangGraph?")
    assert result.intent == "investigative"


def test_summary_request_is_investigative():
    with mock_llm('{"intent": "investigative", "reason": "requesting summary of stored data"}'):
        result = classify_intent("Give me a full summary of the CDP discussions")
    assert result.intent == "investigative"


def test_decision_query_is_investigative():
    with mock_llm('{"intent": "investigative", "reason": "querying decisions"}'):
        result = classify_intent("What were the action items from last week?")
    assert result.intent == "investigative"


def test_who_said_is_investigative():
    with mock_llm('{"intent": "investigative", "reason": "querying transcript content"}'):
        result = classify_intent("Who raised the governance issue?")
    assert result.intent == "investigative"


# ── Correction ────────────────────────────────────────────────────────────────

def test_explicit_correction_is_correction():
    with mock_llm('{"intent": "correction", "reason": "user rejecting prior answer", "hint": "architecture discussions"}'):
        result = classify_intent("No that's wrong, try looking in the architecture discussions")
    assert result.intent == "correction"


def test_soft_redirect_is_correction():
    with mock_llm('{"intent": "correction", "reason": "user redirecting search", "hint": "Q1 planning"}'):
        result = classify_intent("Actually look in the Q1 planning folder instead")
    assert result.intent == "correction"


def test_correction_hint_extracted():
    with mock_llm('{"intent": "correction", "reason": "redirect", "hint": "data governance"}'):
        result = classify_intent("Try looking at the data governance segment")
    assert result.intent == "correction"
    assert result.hint is not None
    assert "governance" in result.hint.lower()


# ── Result shape ──────────────────────────────────────────────────────────────

def test_result_has_intent_and_reason():
    with mock_llm('{"intent": "investigative", "reason": "meeting question"}'):
        result = classify_intent("What was discussed?")
    assert isinstance(result, IntentResult)
    assert result.intent in {"conversational", "investigative", "correction"}
    assert result.reason


def test_malformed_llm_response_defaults_to_investigative():
    with mock_llm("sorry I cannot help with that"):
        result = classify_intent("What was discussed?")
    assert result.intent == "investigative"
