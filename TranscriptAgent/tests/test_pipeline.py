from __future__ import annotations

from pathlib import Path

from TranscriptAgent.agents.research import run_research
from TranscriptAgent.ingestion.loader import load_transcript
from TranscriptAgent.ingestion.temporal_scorer import compute_temporal_weight
from TranscriptAgent.process import ingest_file
from TranscriptAgent.schemas import Idea


FIXTURE = Path(__file__).parent / "fixtures" / "sample_meeting.txt"


def test_loader_parses_turns():
    t = load_transcript(FIXTURE, "MyProject")
    assert t.project == "MyProject"
    assert len(t.turns) == 5
    assert t.turns[0].speaker == "Quan"


def test_end_to_end_ingest(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "data" / "knowledge.db"))
    monkeypatch.setenv("GRAPH_PATH", str(tmp_path / "data" / "graph.json"))
    monkeypatch.setenv("VECTOR_DB_PATH", str(tmp_path / "data" / "vector.db"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "data" / "outputs"))

    res = ingest_file(FIXTURE, "MyProject")
    assert res["status"] == "ok"
    assert res["segments"] > 0
    assert Path(res["artifact_dir"]).exists()


def test_research_returns_context(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "data" / "knowledge.db"))
    monkeypatch.setenv("GRAPH_PATH", str(tmp_path / "data" / "graph.json"))
    monkeypatch.setenv("VECTOR_DB_PATH", str(tmp_path / "data" / "vector.db"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "data" / "outputs"))

    ingest_file(FIXTURE, "MyProject")
    result = run_research("What is the agent architecture?", project="MyProject")
    assert result["context"]


def test_temporal_weight_favors_recent_superseding():
    old = Idea("a", "old", "Quan", "proposed", None, "", "Agent Architecture", __import__("datetime").date(2025, 1, 1))
    new = Idea("b", "new", "Quan", "confirmed", "a", "", "Agent Architecture", __import__("datetime").date(2026, 4, 1))
    from datetime import date
    assert compute_temporal_weight(new, date(2026, 4, 8)) > compute_temporal_weight(old, date(2026, 4, 8))
