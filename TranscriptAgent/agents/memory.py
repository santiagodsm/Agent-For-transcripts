from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path


class ConversationMemory:
    """SQLite-backed per-scope conversation history."""

    def __init__(self, db_path: Path | None = None, max_turns: int = 20):
        if db_path is None:
            from TranscriptAgent.config import load_settings
            settings = load_settings()
            db_path = settings.db_path.parent / "memory.db"
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_turns = max_turns
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scope TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            con.execute("CREATE INDEX IF NOT EXISTS idx_turns_scope ON turns(scope)")

    @staticmethod
    def scope_key(projects: list[str], subfolders: list[str]) -> str:
        """Deterministic key for a given scope combination."""
        parts = sorted(projects) + sorted(subfolders)
        return "|".join(parts) if parts else "__global__"

    def add_turn(self, scope: str, role: str, content: str) -> None:
        now = datetime.utcnow().isoformat()
        with self._conn() as con:
            con.execute(
                "INSERT INTO turns (scope, role, content, created_at) VALUES (?, ?, ?, ?)",
                (scope, role, content, now),
            )
        self._trim(scope)

    def get_history(self, scope: str) -> list[dict]:
        with self._conn() as con:
            rows = con.execute(
                "SELECT role, content, created_at FROM turns WHERE scope = ? ORDER BY id ASC",
                (scope,),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear(self, scope: str) -> None:
        with self._conn() as con:
            con.execute("DELETE FROM turns WHERE scope = ?", (scope,))

    def _trim(self, scope: str) -> None:
        """Keep only the most recent max_turns turns for this scope."""
        with self._conn() as con:
            count = con.execute(
                "SELECT COUNT(*) FROM turns WHERE scope = ?", (scope,)
            ).fetchone()[0]
            if count > self.max_turns:
                excess = count - self.max_turns
                con.execute("""
                    DELETE FROM turns WHERE id IN (
                        SELECT id FROM turns WHERE scope = ? ORDER BY id ASC LIMIT ?
                    )
                """, (scope, excess))
