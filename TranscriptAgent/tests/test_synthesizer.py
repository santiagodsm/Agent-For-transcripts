from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from TranscriptAgent.agents.synthesizer import Synthesizer, SynthesisResult
from TranscriptAgent.agents.retriever import RetrievalResult


def make_segment(seg_id: str, topic: str, text: str) -> dict:
    return {
        "segment_id": seg_id,
        "project": "proj",
        "meeting_title": "april_meeting",
        "meeting_date": "2026-04-11",
        "topic": topic,
        "summary": text[:80],
        "full_text": text,
        "speakers": "Quan",
    }


def mock_llm(response: str):
    client = MagicMock()
    client.complete.return_value = response
    return patch("TranscriptAgent.agents.synthesizer.get_client", return_value=client)


GOOD_LLM_RESPONSE = """{
  "answer": "The team decided to use LangGraph as the orchestration framework, confirmed by Quan in the April meeting.",
  "sources": [
    {
      "segment_id": "s1",
      "project": "proj",
      "meeting_title": "april_meeting",
      "topic": "Agent Architecture",
      "excerpt": "LangGraph remains our framework."
    }
  ]
}"""


# ── Answer is synthesized, not raw passages ───────────────────────────────────

def test_answer_is_not_raw_passage():
    retrieval = RetrievalResult(
        segments=[make_segment("s1", "Agent Architecture", "LangGraph remains our framework.")],
        rounds_used=1,
        exhausted=False,
    )
    with mock_llm(GOOD_LLM_RESPONSE):
        synth = Synthesizer()
        result = synth.synthesize("What framework did we decide on?", retrieval, history=[])
    assert isinstance(result, SynthesisResult)
    assert "LangGraph" in result.answer
    assert result.answer != "LangGraph remains our framework."


def test_sources_are_cited():
    retrieval = RetrievalResult(
        segments=[make_segment("s1", "Agent Architecture", "LangGraph remains our framework.")],
        rounds_used=1,
        exhausted=False,
    )
    with mock_llm(GOOD_LLM_RESPONSE):
        synth = Synthesizer()
        result = synth.synthesize("What framework?", retrieval, history=[])
    assert len(result.sources) > 0
    assert result.sources[0]["topic"] == "Agent Architecture"


# ── Confidence levels ──────────────────────────────────────────────────────────

def test_high_confidence_with_multiple_segments():
    segs = [
        make_segment("s1", "Architecture", "We chose LangGraph."),
        make_segment("s2", "Architecture", "LangGraph confirmed again in follow-up."),
        make_segment("s3", "Architecture", "Team aligned on LangGraph decision."),
    ]
    retrieval = RetrievalResult(segments=segs, rounds_used=1, exhausted=False)
    synth = Synthesizer()
    confidence = synth._compute_confidence(retrieval)
    assert confidence["level"] == "high"


def test_moderate_confidence_with_one_segment():
    retrieval = RetrievalResult(
        segments=[make_segment("s1", "Architecture", "LangGraph mentioned once.")],
        rounds_used=2,
        exhausted=False,
    )
    synth = Synthesizer()
    confidence = synth._compute_confidence(retrieval)
    assert confidence["level"] == "moderate"


def test_low_confidence_when_rounds_exhausted_with_results():
    retrieval = RetrievalResult(
        segments=[make_segment("s1", "Architecture", "partial info")],
        rounds_used=3,
        exhausted=False,
    )
    synth = Synthesizer()
    # Max rounds reached means lower confidence
    confidence = synth._compute_confidence(retrieval, max_rounds=3)
    assert confidence["level"] in {"low", "moderate"}


def test_not_found_when_no_segments():
    retrieval = RetrievalResult(segments=[], rounds_used=3, exhausted=True)
    synth = Synthesizer()
    confidence = synth._compute_confidence(retrieval)
    assert confidence["level"] == "not_found"


# ── Confidence at bottom ──────────────────────────────────────────────────────

def test_confidence_in_result():
    retrieval = RetrievalResult(
        segments=[make_segment("s1", "Topic", "some content here")],
        rounds_used=1,
        exhausted=False,
    )
    with mock_llm(GOOD_LLM_RESPONSE):
        synth = Synthesizer()
        result = synth.synthesize("What happened?", retrieval, history=[])
    assert result.confidence is not None
    assert result.confidence["level"] in {"high", "moderate", "low", "not_found"}
    assert "explanation" in result.confidence


# ── Not found returns partial info ────────────────────────────────────────────

def test_not_found_returns_graceful_message():
    retrieval = RetrievalResult(segments=[], rounds_used=3, exhausted=True)
    with mock_llm('{"answer": "I could not find relevant content.", "sources": []}'):
        synth = Synthesizer()
        result = synth.synthesize("What is the meaning of life?", retrieval, history=[])
    assert result.confidence["level"] == "not_found"
    assert isinstance(result.answer, str)


# ── Malformed LLM response handled gracefully ─────────────────────────────────

def test_malformed_llm_response_handled():
    retrieval = RetrievalResult(
        segments=[make_segment("s1", "Topic", "LangGraph is the framework.")],
        rounds_used=1,
        exhausted=False,
    )
    with mock_llm("sorry I cannot answer this"):
        synth = Synthesizer()
        result = synth.synthesize("What framework?", retrieval, history=[])
    assert isinstance(result, SynthesisResult)
    assert result.answer  # some answer is returned even on failure
