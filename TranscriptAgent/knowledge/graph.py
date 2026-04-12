from __future__ import annotations

import json
import sqlite3
from collections import deque
from pathlib import Path


class KnowledgeGraph:
    """SQLite-backed knowledge graph. Replaces the graph.json file store.

    Interface is identical to the previous in-memory implementation so
    nothing else in the codebase needs to change.
    """

    def __init__(self, db_path: Path | None = None, graph_path: Path | None = None):
        # Accept either db_path (new) or graph_path (legacy kwarg) for compatibility
        if db_path is not None:
            self.db_path = Path(db_path)
        elif graph_path is not None:
            # Derive a .db path next to the old .json path
            self.db_path = Path(graph_path).with_suffix(".db")
        else:
            from TranscriptAgent.config import load_settings
            settings = load_settings()
            self.db_path = settings.db_path.parent / "graph.db"

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._maybe_migrate(graph_path)

    # ── Setup ──────────────────────────────────────────────────────────────────

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self) -> None:
        with self._conn() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id   TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    props     TEXT NOT NULL DEFAULT '{}'
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS edges (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    src       TEXT NOT NULL,
                    dst       TEXT NOT NULL,
                    edge_type TEXT NOT NULL,
                    props     TEXT NOT NULL DEFAULT '{}'
                )
            """)
            con.execute("CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(node_type)")

    def _maybe_migrate(self, graph_path: Path | None) -> None:
        """One-time migration from graph.json if it exists and has not been migrated."""
        candidates = []
        if graph_path is not None:
            candidates.append(Path(graph_path))
        # Also check the default location
        try:
            from TranscriptAgent.config import load_settings
            candidates.append(load_settings().graph_path)
        except Exception:
            pass

        for p in candidates:
            if not p.exists() or p.suffix != ".json":
                continue
            with self._conn() as con:
                already = con.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
            if already > 0:
                continue  # already migrated
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                with self._conn() as con:
                    for node_id, attrs in data.get("nodes", {}).items():
                        node_type = attrs.pop("type", "Unknown")
                        con.execute(
                            "INSERT OR IGNORE INTO nodes (node_id, node_type, props) VALUES (?, ?, ?)",
                            (node_id, node_type, json.dumps(attrs)),
                        )
                    for e in data.get("edges", []):
                        con.execute(
                            "INSERT INTO edges (src, dst, edge_type, props) VALUES (?, ?, ?, ?)",
                            (e["src"], e["dst"], e["type"], json.dumps(e.get("props", {}))),
                        )
            except Exception:
                pass  # migration is best-effort

    # ── Write ──────────────────────────────────────────────────────────────────

    def add_node(self, node_id: str, node_type: str, **props) -> None:
        with self._conn() as con:
            existing = con.execute(
                "SELECT props FROM nodes WHERE node_id = ?", (node_id,)
            ).fetchone()
            if existing:
                merged = {**json.loads(existing["props"]), **props}
                con.execute(
                    "UPDATE nodes SET node_type = ?, props = ? WHERE node_id = ?",
                    (node_type, json.dumps(merged), node_id),
                )
            else:
                con.execute(
                    "INSERT INTO nodes (node_id, node_type, props) VALUES (?, ?, ?)",
                    (node_id, node_type, json.dumps(props)),
                )

    def add_edge(self, src: str, dst: str, edge_type: str, **props) -> None:
        with self._conn() as con:
            con.execute(
                "INSERT INTO edges (src, dst, edge_type, props) VALUES (?, ?, ?, ?)",
                (src, dst, edge_type, json.dumps(props)),
            )

    # ── Read ───────────────────────────────────────────────────────────────────

    def get_node(self, node_id: str) -> dict | None:
        with self._conn() as con:
            row = con.execute(
                "SELECT node_id, node_type, props FROM nodes WHERE node_id = ?", (node_id,)
            ).fetchone()
        if not row:
            return None
        return {"type": row["node_type"], **json.loads(row["props"])}

    def get_edges_out(self, node_id: str) -> list[tuple[str, str, dict]]:
        with self._conn() as con:
            rows = con.execute(
                "SELECT dst, edge_type, props FROM edges WHERE src = ?", (node_id,)
            ).fetchall()
        return [(r["dst"], r["edge_type"], json.loads(r["props"])) for r in rows]

    def get_edges_in(self, node_id: str) -> list[tuple[str, str, dict]]:
        with self._conn() as con:
            rows = con.execute(
                "SELECT src, edge_type, props FROM edges WHERE dst = ?", (node_id,)
            ).fetchall()
        return [(r["src"], r["edge_type"], json.loads(r["props"])) for r in rows]

    # ── Traverse ───────────────────────────────────────────────────────────────

    def traverse(self, start_terms: list[str], project: str | None = None, max_hops: int = 2) -> set[str]:
        lowered = [t.lower() for t in start_terms if t]
        if not lowered:
            return set()

        # Find seed nodes whose serialized props contain any search term
        with self._conn() as con:
            all_nodes = con.execute(
                "SELECT node_id, node_type, props FROM nodes"
            ).fetchall()

        hits: set[str] = set()
        for row in all_nodes:
            text = (row["node_id"] + " " + row["node_type"] + " " + row["props"]).lower()
            if not any(term in text for term in lowered):
                continue
            if project:
                props = json.loads(row["props"])
                node_project = props.get("project")
                if node_project not in (None, project):
                    continue
            hits.add(row["node_id"])

        if not hits:
            return set()

        # BFS up to max_hops
        visited = set(hits)
        queue: deque[tuple[str, int]] = deque((n, 0) for n in hits)

        with self._conn() as con:
            while queue:
                node, depth = queue.popleft()
                if depth >= max_hops:
                    continue
                neighbors_out = con.execute(
                    "SELECT dst FROM edges WHERE src = ?", (node,)
                ).fetchall()
                neighbors_in = con.execute(
                    "SELECT src FROM edges WHERE dst = ?", (node,)
                ).fetchall()
                for r in neighbors_out:
                    n = r["dst"]
                    if n not in visited:
                        visited.add(n)
                        queue.append((n, depth + 1))
                for r in neighbors_in:
                    n = r["src"]
                    if n not in visited:
                        visited.add(n)
                        queue.append((n, depth + 1))

        return visited

    # ── Compatibility no-ops ───────────────────────────────────────────────────

    def save(self) -> None:
        """No-op — SQLite writes are immediate. Kept for interface compatibility."""
        pass

    def load(self) -> None:
        """No-op — SQLite reads are always live. Kept for interface compatibility."""
        pass
