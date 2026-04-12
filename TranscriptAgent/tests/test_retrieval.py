from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from TranscriptAgent.agents.retriever import MultiRoundRetriever, RetrievalResult


def make_segment(seg_id: str, topic: str, text: str, project: str = "proj") -> dict:
    return {
        "segment_id": seg_id,
        "project": project,
        "meeting_title": "test_meeting",
        "meeting_date": "2026-04-11",
        "topic": topic,
        "summary": text[:80],
        "full_text": text,
        "speakers": "Quan",
    }


def mock_graph_search(segments):
    """Returns a mock KnowledgeGraph that always returns the given segment IDs."""
    graph = MagicMock()
    graph.traverse.return_value = {s["segment_id"] for s in segments}
    return graph


def mock_vector_search(segments):
    """Returns a mock VectorStore that always returns the given segment hits."""
    vs = MagicMock()
    vs.search.return_value = [{"id": s["segment_id"], "score": 0.9} for s in segments]
    return vs


def mock_doc_store(segments):
    store = MagicMock()
    store.get_segments.return_value = segments
    store.get_ideas.return_value = []
    return store


# ── Finds answer in round 1 ───────────────────────────────────────────────────

def test_finds_result_in_round_1(tmp_path):
    segs = [make_segment("s1", "Agent Architecture", "We decided to use LangGraph as our framework.")]
    retriever = MultiRoundRetriever(
        doc_store=mock_doc_store(segs),
        graph=mock_graph_search(segs),
        vectors=mock_vector_search(segs),
        max_rounds=3,
    )
    result = retriever.search("What framework did we decide on?", project="proj")
    assert isinstance(result, RetrievalResult)
    assert len(result.segments) > 0
    assert result.rounds_used == 1


# ── Falls back to vector on graph miss ───────────────────────────────────────

def test_falls_back_to_vector_when_graph_misses(tmp_path):
    segs = [make_segment("s1", "Agent Architecture", "LangGraph is the chosen framework.")]
    empty_graph = MagicMock()
    empty_graph.traverse.return_value = set()  # graph finds nothing
    vs = mock_vector_search(segs)
    store = mock_doc_store(segs)

    retriever = MultiRoundRetriever(
        doc_store=store,
        graph=empty_graph,
        vectors=vs,
        max_rounds=3,
    )
    result = retriever.search("What framework?", project="proj")
    assert len(result.segments) > 0


# ── Exhausts rounds and returns partial ──────────────────────────────────────

def test_returns_partial_after_exhausting_rounds():
    empty_graph = MagicMock()
    empty_graph.traverse.return_value = set()
    empty_vs = MagicMock()
    empty_vs.search.return_value = []
    store = mock_doc_store([])

    retriever = MultiRoundRetriever(
        doc_store=store,
        graph=empty_graph,
        vectors=empty_vs,
        max_rounds=2,
    )
    result = retriever.search("What is the meaning of life?", project="proj")
    assert isinstance(result, RetrievalResult)
    assert result.exhausted is True
    assert result.segments == []


# ── No duplicate searches ─────────────────────────────────────────────────────

def test_no_duplicate_queries_across_rounds():
    empty_graph = MagicMock()
    empty_graph.traverse.return_value = set()
    empty_vs = MagicMock()
    empty_vs.search.return_value = []
    store = mock_doc_store([])

    retriever = MultiRoundRetriever(
        doc_store=store,
        graph=empty_graph,
        vectors=empty_vs,
        max_rounds=3,
    )
    retriever.search("agent architecture decision", project="proj")
    queries_used = retriever.tried_queries
    assert len(queries_used) == len(set(queries_used))


# ── Correction hint narrows search ───────────────────────────────────────────

def test_correction_hint_is_used_in_search():
    segs = [make_segment("s1", "Data Governance", "We need a data catalog for MDM.")]
    graph = mock_graph_search(segs)
    vs = mock_vector_search(segs)
    store = mock_doc_store(segs)

    retriever = MultiRoundRetriever(
        doc_store=store,
        graph=graph,
        vectors=vs,
        max_rounds=3,
    )
    result = retriever.search(
        "What did we say about data?",
        project="proj",
        correction_hint="data governance",
    )
    assert len(result.segments) > 0
    # Check that at least one traversal call included the hint terms
    all_terms_used = [call[0][0] for call in graph.traverse.call_args_list]
    assert any(
        any("governance" in t or "data" in t for t in terms)
        for terms in all_terms_used
    )


# ── Result shape ──────────────────────────────────────────────────────────────

def test_result_contains_required_fields():
    segs = [make_segment("s1", "Topic", "Some discussion happened here.")]
    retriever = MultiRoundRetriever(
        doc_store=mock_doc_store(segs),
        graph=mock_graph_search(segs),
        vectors=mock_vector_search(segs),
        max_rounds=3,
    )
    result = retriever.search("what happened?", project="proj")
    assert hasattr(result, "segments")
    assert hasattr(result, "rounds_used")
    assert hasattr(result, "exhausted")
    assert isinstance(result.rounds_used, int)
    assert isinstance(result.exhausted, bool)
