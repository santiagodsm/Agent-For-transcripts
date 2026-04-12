from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    segments: list[dict]
    rounds_used: int
    exhausted: bool
    tried_queries: list[str] = field(default_factory=list)


class MultiRoundRetriever:
    """Multi-round retrieval: graph-first, then vector fallback, then sub-questions."""

    def __init__(self, doc_store, graph, vectors, max_rounds: int = 3):
        self.doc_store = doc_store
        self.graph = graph
        self.vectors = vectors
        self.max_rounds = max_rounds
        self.tried_queries: list[str] = []

    def search(
        self,
        question: str,
        project: str | None = None,
        correction_hint: str | None = None,
    ) -> RetrievalResult:
        self.tried_queries = []

        # Merge correction hint into the question terms for round 1
        base_query = f"{question} {correction_hint}" if correction_hint else question

        all_segments = self.doc_store.get_segments(project=project)
        found: list[dict] = []

        for round_num in range(1, self.max_rounds + 1):
            query = self._query_for_round(base_query, round_num, found)

            if query in self.tried_queries:
                continue
            self.tried_queries.append(query)

            terms = [t.strip().lower() for t in query.split() if len(t.strip()) > 2]

            # Step 1 — graph traversal
            graph_nodes = self.graph.traverse(terms, project=project, max_hops=2)
            candidates = [s for s in all_segments if s["segment_id"] in graph_nodes]

            # Step 2 — vector fallback if graph missed
            if not candidates:
                vec_hits = self.vectors.search(query, top_k=20, project=project)
                ids = {h["id"] for h in vec_hits}
                candidates = [s for s in all_segments if s["segment_id"] in ids]

            # Merge without duplicates
            existing_ids = {s["segment_id"] for s in found}
            new = [s for s in candidates if s["segment_id"] not in existing_ids]
            found.extend(new)

            if self._sufficient(found):
                return RetrievalResult(
                    segments=self._rank(found, terms),
                    rounds_used=round_num,
                    exhausted=False,
                    tried_queries=self.tried_queries,
                )

        return RetrievalResult(
            segments=self._rank(found, [t.lower() for t in question.split() if len(t) > 2]),
            rounds_used=self.max_rounds,
            exhausted=len(found) == 0,
            tried_queries=self.tried_queries,
        )

    def _query_for_round(self, base_query: str, round_num: int, found_so_far: list[dict]) -> str:
        if round_num == 1:
            return base_query
        if round_num == 2:
            # Remove stop words and try with core nouns only
            stop = {"what", "did", "was", "the", "about", "tell", "me", "how", "who", "when", "where", "is", "are", "a", "an"}
            words = [w for w in base_query.lower().split() if w not in stop and len(w) > 2]
            return " ".join(words) if words else base_query
        if round_num == 3:
            # Sub-question: take first half of terms and last half separately, merged
            words = base_query.split()
            mid = max(1, len(words) // 2)
            return " ".join(words[:mid])
        return base_query

    def _sufficient(self, segments: list[dict]) -> bool:
        return len(segments) >= 1

    def _rank(self, segments: list[dict], terms: list[str]) -> list[dict]:
        def score(seg: dict) -> tuple[int, str]:
            text = (seg.get("full_text", "") + " " + seg.get("topic", "")).lower()
            relevance = sum(1 for t in terms if t in text)
            return relevance, seg.get("meeting_date", "")

        return sorted(segments, key=score, reverse=True)
