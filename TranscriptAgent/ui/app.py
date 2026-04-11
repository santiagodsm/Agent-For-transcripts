from __future__ import annotations

"""Minimal placeholder for future Chainlit/Streamlit UI wiring."""

from TranscriptAgent.agents.research import run_research


def ask(question: str, project: str | None = None) -> dict:
    return run_research(question, project)
