from __future__ import annotations

import sqlite3
from pathlib import Path


class DocumentStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._conn() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS segments (
                    segment_id TEXT PRIMARY KEY,
                    project TEXT,
                    meeting_title TEXT,
                    meeting_date TEXT,
                    topic TEXT,
                    summary TEXT,
                    full_text TEXT,
                    speakers TEXT
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS ideas (
                    idea_id TEXT PRIMARY KEY,
                    segment_id TEXT,
                    topic TEXT,
                    statement TEXT,
                    speaker TEXT,
                    stance TEXT,
                    supersedes TEXT,
                    meeting_date TEXT
                )
                """
            )

    def upsert_segment(self, payload: dict) -> None:
        with self._conn() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO segments
                (segment_id, project, meeting_title, meeting_date, topic, summary, full_text, speakers)
                VALUES (:segment_id,:project,:meeting_title,:meeting_date,:topic,:summary,:full_text,:speakers)
                """,
                payload,
            )

    def upsert_idea(self, payload: dict) -> None:
        with self._conn() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO ideas
                (idea_id, segment_id, topic, statement, speaker, stance, supersedes, meeting_date)
                VALUES (:idea_id,:segment_id,:topic,:statement,:speaker,:stance,:supersedes,:meeting_date)
                """,
                payload,
            )

    def get_segments(self, project: str | None = None) -> list[dict]:
        q = "SELECT segment_id, project, meeting_title, meeting_date, topic, summary, full_text, speakers FROM segments"
        args: tuple = ()
        if project:
            q += " WHERE project = ?"
            args = (project,)
        with self._conn() as con:
            rows = con.execute(q, args).fetchall()
        cols = ["segment_id", "project", "meeting_title", "meeting_date", "topic", "summary", "full_text", "speakers"]
        return [dict(zip(cols, row)) for row in rows]

    def get_ideas(self, project: str | None = None) -> list[dict]:
        q = "SELECT i.idea_id, i.segment_id, i.topic, i.statement, i.speaker, i.stance, i.supersedes, i.meeting_date FROM ideas i JOIN segments s ON s.segment_id=i.segment_id"
        args: tuple = ()
        if project:
            q += " WHERE s.project = ?"
            args = (project,)
        with self._conn() as con:
            rows = con.execute(q, args).fetchall()
        cols = ["idea_id", "segment_id", "topic", "statement", "speaker", "stance", "supersedes", "meeting_date"]
        return [dict(zip(cols, row)) for row in rows]
