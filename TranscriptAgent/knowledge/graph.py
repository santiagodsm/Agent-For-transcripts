from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path


class KnowledgeGraph:
    def __init__(self, graph_path: Path):
        self.graph_path = graph_path
        self.graph_path.parent.mkdir(parents=True, exist_ok=True)
        self.nodes: dict[str, dict] = {}
        self.edges_out: dict[str, list[tuple[str, str, dict]]] = defaultdict(list)
        self.edges_in: dict[str, list[tuple[str, str, dict]]] = defaultdict(list)
        if self.graph_path.exists():
            self.load()

    def add_node(self, node_id: str, node_type: str, **props) -> None:
        cur = self.nodes.get(node_id, {})
        cur.update({"type": node_type, **props})
        self.nodes[node_id] = cur

    def add_edge(self, src: str, dst: str, edge_type: str, **props) -> None:
        self.edges_out[src].append((dst, edge_type, props))
        self.edges_in[dst].append((src, edge_type, props))

    def traverse(self, start_terms: list[str], project: str | None = None, max_hops: int = 2) -> set[str]:
        lowered = [t.lower() for t in start_terms if t]
        hits = set()
        for node_id, attrs in self.nodes.items():
            text = " ".join(str(v) for v in attrs.values()).lower()
            if any(term in text for term in lowered):
                if project and attrs.get("project") not in {None, project}:
                    continue
                hits.add(node_id)

        visited = set(hits)
        q = deque([(n, 0) for n in hits])
        while q:
            node, depth = q.popleft()
            if depth >= max_hops:
                continue
            neighbors = [dst for dst, _, _ in self.edges_out.get(node, [])] + [src for src, _, _ in self.edges_in.get(node, [])]
            for n in neighbors:
                if n not in visited:
                    visited.add(n)
                    q.append((n, depth + 1))
        return visited

    def save(self) -> None:
        payload = {
            "nodes": self.nodes,
            "edges": [
                {"src": src, "dst": dst, "type": typ, "props": props}
                for src, entries in self.edges_out.items()
                for dst, typ, props in entries
            ],
        }
        self.graph_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load(self) -> None:
        data = json.loads(self.graph_path.read_text(encoding="utf-8"))
        self.nodes = data.get("nodes", {})
        self.edges_out = defaultdict(list)
        self.edges_in = defaultdict(list)
        for e in data.get("edges", []):
            self.edges_out[e["src"]].append((e["dst"], e["type"], e.get("props", {})))
            self.edges_in[e["dst"]].append((e["src"], e["type"], e.get("props", {})))
