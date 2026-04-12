from __future__ import annotations

from datetime import date, datetime

from TranscriptAgent.config import load_settings
from TranscriptAgent.ingestion.temporal_scorer import compute_temporal_weight
from TranscriptAgent.knowledge.document_store import DocumentStore
from TranscriptAgent.knowledge.graph import KnowledgeGraph
from TranscriptAgent.knowledge.vector_store import VectorStore


def run_research(query: str, project: str | None = None) -> dict:
    settings = load_settings()
    docs = DocumentStore(settings.db_path)
    graph = KnowledgeGraph(db_path=settings.graph_db_path, graph_path=settings.graph_path)
    vectors = VectorStore(settings.vector_db_path)

    terms = [t.strip().lower() for t in query.split() if len(t.strip()) > 2]
    graph_nodes = graph.traverse(terms, project=project, max_hops=2)

    segments = docs.get_segments(project=project)
    selected = [s for s in segments if s["segment_id"] in graph_nodes]

    if not selected:
        vec_hits = vectors.search(query, top_k=20, project=project)
        ids = {h["id"] for h in vec_hits}
        selected = [s for s in segments if s["segment_id"] in ids]

    ideas = docs.get_ideas(project=project)
    idea_weights = {}
    for idea in ideas:
        dt = datetime.strptime(idea["meeting_date"], "%Y-%m-%d").date()
        w = compute_temporal_weight(
            type("I", (), {
                "meeting_date": dt,
                "supersedes": idea["supersedes"],
                "stance": idea["stance"],
            })(),
            today=date.today(),
            mention_count=1,
            half_life_days=settings.half_life_days,
        )
        idea_weights[idea["idea_id"]] = w

    # Rank segments by query hit + newest date heuristic
    def score(seg: dict) -> tuple[int, str]:
        rel = sum(1 for t in terms if t in seg["full_text"].lower() or t in seg["topic"].lower())
        return rel, seg["meeting_date"]

    selected = sorted(selected, key=score, reverse=True)

    context = []
    for seg in selected:
        context.append(
            {
                "citation": f"[Project: {seg['project']} | Meeting: {seg['meeting_title']} | Topic: {seg['topic']}]",
                "text": seg["full_text"],
            }
        )

    return {
        "query": query,
        "project": project,
        "segments": selected,
        "idea_weights": idea_weights,
        "context": context,
    }
