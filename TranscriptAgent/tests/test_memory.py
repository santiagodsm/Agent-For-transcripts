from __future__ import annotations

import pytest
from pathlib import Path

from TranscriptAgent.agents.memory import ConversationMemory


@pytest.fixture
def mem(tmp_path):
    db = tmp_path / "memory.db"
    return ConversationMemory(db_path=db, max_turns=5)


# ── Basic save and load ───────────────────────────────────────────────────────

def test_add_and_retrieve_turns(mem):
    mem.add_turn("proj_a", role="user", content="What did we decide?")
    mem.add_turn("proj_a", role="assistant", content="You decided to use LangGraph.")
    history = mem.get_history("proj_a")
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"


def test_empty_scope_returns_empty_list(mem):
    assert mem.get_history("nonexistent_scope") == []


# ── Scope isolation ───────────────────────────────────────────────────────────

def test_scopes_are_isolated(mem):
    mem.add_turn("proj_a", role="user", content="Question about A")
    mem.add_turn("proj_b", role="user", content="Question about B")
    assert len(mem.get_history("proj_a")) == 1
    assert len(mem.get_history("proj_b")) == 1
    assert mem.get_history("proj_a")[0]["content"] == "Question about A"
    assert mem.get_history("proj_b")[0]["content"] == "Question about B"


def test_combined_scope_key(mem):
    key = ConversationMemory.scope_key(["proj_a", "proj_b"], [])
    assert "proj_a" in key
    assert "proj_b" in key


def test_scope_key_is_order_independent():
    key1 = ConversationMemory.scope_key(["proj_a", "proj_b"], [])
    key2 = ConversationMemory.scope_key(["proj_b", "proj_a"], [])
    assert key1 == key2


# ── Max turns truncation ──────────────────────────────────────────────────────

def test_max_turns_truncates_oldest(mem):
    for i in range(7):
        mem.add_turn("proj_a", role="user", content=f"message {i}")
    history = mem.get_history("proj_a")
    assert len(history) == 5
    assert history[0]["content"] == "message 2"
    assert history[-1]["content"] == "message 6"


# ── Persistence across restarts ───────────────────────────────────────────────

def test_memory_persists_across_instances(tmp_path):
    db = tmp_path / "memory.db"
    mem1 = ConversationMemory(db_path=db, max_turns=10)
    mem1.add_turn("proj_a", role="user", content="persistent question")
    mem1.add_turn("proj_a", role="assistant", content="persistent answer")

    mem2 = ConversationMemory(db_path=db, max_turns=10)
    history = mem2.get_history("proj_a")
    assert len(history) == 2
    assert history[0]["content"] == "persistent question"


# ── Clear ─────────────────────────────────────────────────────────────────────

def test_clear_scope(mem):
    mem.add_turn("proj_a", role="user", content="hello")
    mem.clear("proj_a")
    assert mem.get_history("proj_a") == []


def test_clear_one_scope_does_not_affect_another(mem):
    mem.add_turn("proj_a", role="user", content="hello a")
    mem.add_turn("proj_b", role="user", content="hello b")
    mem.clear("proj_a")
    assert mem.get_history("proj_a") == []
    assert len(mem.get_history("proj_b")) == 1
