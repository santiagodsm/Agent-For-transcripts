from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from pathlib import Path


TOKEN = re.compile(r"[a-zA-Z0-9_]+")


class VectorStore:
    """Lightweight lexical vector index using TF cosine similarity in SQLite."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._conn() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, project TEXT, text TEXT)"
            )

    def upsert(self, item_id: str, text: str, project: str) -> None:
        with self._conn() as con:
            con.execute("INSERT OR REPLACE INTO vectors (id, project, text) VALUES (?, ?, ?)", (item_id, project, text))

    def search(self, query: str, top_k: int = 20, project: str | None = None) -> list[dict]:
        q = "SELECT id, project, text FROM vectors"
        args: tuple = ()
        if project:
            q += " WHERE project = ?"
            args = (project,)
        with self._conn() as con:
            rows = con.execute(q, args).fetchall()

        qv = _tf(query)
        scored = []
        for item_id, proj, text in rows:
            score = _cosine(qv, _tf(text))
            if score > 0:
                scored.append({"id": item_id, "project": proj, "score": score, "text": text})
        return sorted(scored, key=lambda x: x["score"], reverse=True)[:top_k]


def _tf(text: str) -> Counter:
    return Counter(TOKEN.findall(text.lower()))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b.get(k, 0) for k in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
