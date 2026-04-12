from __future__ import annotations

import pytest
from pathlib import Path

from TranscriptAgent.knowledge.graph import KnowledgeGraph


@pytest.fixture
def graph(tmp_path):
    db = tmp_path / "graph.db"
    return KnowledgeGraph(db_path=db)


# ── Nodes ─────────────────────────────────────────────────────────────────────

def test_add_and_retrieve_node(graph):
    graph.add_node("proj:MyProject", "Project", name="MyProject", project="MyProject")
    node = graph.get_node("proj:MyProject")
    assert node is not None
    assert node["type"] == "Project"
    assert node["name"] == "MyProject"


def test_add_node_upserts(graph):
    graph.add_node("n1", "Entity", name="LangGraph")
    graph.add_node("n1", "Entity", name="LangGraph", version="0.2")
    node = graph.get_node("n1")
    assert node["version"] == "0.2"
    assert node["name"] == "LangGraph"


def test_get_nonexistent_node_returns_none(graph):
    assert graph.get_node("does_not_exist") is None


# ── Edges ─────────────────────────────────────────────────────────────────────

def test_add_and_retrieve_edges(graph):
    graph.add_node("meeting:1", "Meeting", title="April Meeting")
    graph.add_node("proj:A", "Project", name="A")
    graph.add_edge("meeting:1", "proj:A", "belongs_to")

    out = graph.get_edges_out("meeting:1")
    assert any(dst == "proj:A" and etype == "belongs_to" for dst, etype, _ in out)


def test_edges_in_tracked(graph):
    graph.add_node("seg:1", "TopicSegment", title="Architecture")
    graph.add_node("meeting:1", "Meeting", title="April")
    graph.add_edge("meeting:1", "seg:1", "has_topic")

    edges_in = graph.get_edges_in("seg:1")
    assert any(src == "meeting:1" and etype == "has_topic" for src, etype, _ in edges_in)


def test_edge_with_props(graph):
    graph.add_node("seg:1", "TopicSegment")
    graph.add_node("idea:1", "Idea")
    graph.add_edge("seg:1", "idea:1", "expresses", stance="confirmed")

    out = graph.get_edges_out("seg:1")
    props = next(props for dst, etype, props in out if dst == "idea:1")
    assert props.get("stance") == "confirmed"


# ── Traverse ──────────────────────────────────────────────────────────────────

def test_traverse_finds_directly_matching_node(graph):
    graph.add_node("seg:arch", "TopicSegment", title="Agent Architecture", project="MyProject")
    found = graph.traverse(["architecture"], project="MyProject")
    assert "seg:arch" in found


def test_traverse_follows_edges(graph):
    graph.add_node("seg:1", "TopicSegment", title="Architecture", project="MyProject")
    graph.add_node("idea:1", "Idea", statement="Use LangGraph", project="MyProject")
    graph.add_edge("seg:1", "idea:1", "expresses")

    found = graph.traverse(["architecture"], project="MyProject", max_hops=1)
    assert "seg:1" in found
    assert "idea:1" in found


def test_traverse_respects_max_hops(graph):
    # chain: seg → idea → entity (3 nodes, 2 hops)
    graph.add_node("seg:1", "TopicSegment", title="Architecture", project="P")
    graph.add_node("idea:1", "Idea", statement="LangGraph", project="P")
    graph.add_node("entity:1", "Entity", name="Anthropic")
    graph.add_edge("seg:1", "idea:1", "expresses")
    graph.add_edge("idea:1", "entity:1", "mentions")

    found_1hop = graph.traverse(["architecture"], project="P", max_hops=1)
    found_2hop = graph.traverse(["architecture"], project="P", max_hops=2)

    assert "entity:1" not in found_1hop
    assert "entity:1" in found_2hop


def test_traverse_respects_project_filter(graph):
    graph.add_node("seg:a", "TopicSegment", title="Architecture", project="ProjectA")
    graph.add_node("seg:b", "TopicSegment", title="Architecture", project="ProjectB")

    found = graph.traverse(["architecture"], project="ProjectA")
    assert "seg:a" in found
    assert "seg:b" not in found


def test_traverse_returns_empty_for_no_match(graph):
    graph.add_node("seg:1", "TopicSegment", title="Unrelated topic", project="P")
    found = graph.traverse(["xyzzy_no_match"], project="P")
    assert len(found) == 0


# ── Persistence ───────────────────────────────────────────────────────────────

def test_data_persists_across_instances(tmp_path):
    db = tmp_path / "graph.db"
    g1 = KnowledgeGraph(db_path=db)
    g1.add_node("n1", "Project", name="MyProject")
    g1.add_node("n2", "Meeting", title="April")
    g1.add_edge("n2", "n1", "belongs_to")

    g2 = KnowledgeGraph(db_path=db)
    assert g2.get_node("n1") is not None
    assert g2.get_node("n1")["name"] == "MyProject"
    out = g2.get_edges_out("n2")
    assert any(dst == "n1" for dst, _, _ in out)


def test_save_is_safe_to_call(graph):
    graph.add_node("n1", "Project", name="Test")
    graph.save()  # should not raise


def test_load_is_safe_to_call(graph):
    graph.load()  # should not raise


# ── Scale sanity ──────────────────────────────────────────────────────────────

def test_handles_many_nodes(graph):
    for i in range(500):
        graph.add_node(f"node:{i}", "Entity", name=f"entity_{i}", project="P")
    found = graph.traverse(["entity_499"], project="P")
    assert f"node:499" in found
