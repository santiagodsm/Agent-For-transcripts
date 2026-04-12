from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime
from pathlib import Path


class DocumentStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as con:
            con.execute("""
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
            """)
            con.execute("""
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
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    file_id TEXT PRIMARY KEY,
                    project TEXT NOT NULL,
                    subfolder TEXT NOT NULL DEFAULT '',
                    filename TEXT NOT NULL,
                    filepath TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'upload',
                    status TEXT NOT NULL DEFAULT 'pending',
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    ingested_at TEXT
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS subfolders (
                    subfolder_id TEXT PRIMARY KEY,
                    project TEXT NOT NULL,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project, name)
                )
            """)

    # ── Segments ──────────────────────────────────────────────────────────────

    def upsert_segment(self, payload: dict) -> None:
        with self._conn() as con:
            con.execute("""
                INSERT OR REPLACE INTO segments
                (segment_id, project, meeting_title, meeting_date, topic, summary, full_text, speakers)
                VALUES (:segment_id,:project,:meeting_title,:meeting_date,:topic,:summary,:full_text,:speakers)
            """, payload)

    def get_segments(self, project: str | None = None) -> list[dict]:
        q = "SELECT * FROM segments"
        args: tuple = ()
        if project:
            q += " WHERE project = ?"
            args = (project,)
        with self._conn() as con:
            return [dict(row) for row in con.execute(q, args).fetchall()]

    # ── Ideas ─────────────────────────────────────────────────────────────────

    def upsert_idea(self, payload: dict) -> None:
        with self._conn() as con:
            con.execute("""
                INSERT OR REPLACE INTO ideas
                (idea_id, segment_id, topic, statement, speaker, stance, supersedes, meeting_date)
                VALUES (:idea_id,:segment_id,:topic,:statement,:speaker,:stance,:supersedes,:meeting_date)
            """, payload)

    def get_ideas(self, project: str | None = None) -> list[dict]:
        q = """
            SELECT i.idea_id, i.segment_id, i.topic, i.statement, i.speaker,
                   i.stance, i.supersedes, i.meeting_date
            FROM ideas i JOIN segments s ON s.segment_id = i.segment_id
        """
        args: tuple = ()
        if project:
            q += " WHERE s.project = ?"
            args = (project,)
        with self._conn() as con:
            return [dict(row) for row in con.execute(q, args).fetchall()]

    # ── Projects ──────────────────────────────────────────────────────────────

    def create_project(self, name: str) -> dict:
        project_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        with self._conn() as con:
            con.execute(
                "INSERT OR IGNORE INTO projects (project_id, name, created_at) VALUES (?, ?, ?)",
                (project_id, name, now),
            )
        return self.get_project(name)

    def get_project(self, name: str) -> dict | None:
        with self._conn() as con:
            row = con.execute("SELECT * FROM projects WHERE name = ?", (name,)).fetchone()
        return dict(row) if row else None

    def list_projects(self) -> list[dict]:
        with self._conn() as con:
            return [dict(row) for row in con.execute("SELECT * FROM projects ORDER BY name").fetchall()]

    def delete_project(self, name: str) -> None:
        with self._conn() as con:
            con.execute("DELETE FROM projects WHERE name = ?", (name,))
            con.execute("DELETE FROM subfolders WHERE project = ?", (name,))
            con.execute("DELETE FROM files WHERE project = ?", (name,))

    # ── Subfolders ────────────────────────────────────────────────────────────

    def create_subfolder(self, project: str, name: str) -> dict:
        subfolder_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        with self._conn() as con:
            con.execute(
                "INSERT OR IGNORE INTO subfolders (subfolder_id, project, name, created_at) VALUES (?, ?, ?, ?)",
                (subfolder_id, project, name, now),
            )
        return self.get_subfolder(project, name)

    def get_subfolder(self, project: str, name: str) -> dict | None:
        with self._conn() as con:
            row = con.execute(
                "SELECT * FROM subfolders WHERE project = ? AND name = ?", (project, name)
            ).fetchone()
        return dict(row) if row else None

    def list_subfolders(self, project: str) -> list[dict]:
        with self._conn() as con:
            return [
                dict(row)
                for row in con.execute(
                    "SELECT * FROM subfolders WHERE project = ? ORDER BY name", (project,)
                ).fetchall()
            ]

    # ── Files ─────────────────────────────────────────────────────────────────

    def register_file(self, project: str, subfolder: str, filename: str, filepath: str, source: str = "upload") -> dict:
        file_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        with self._conn() as con:
            con.execute("""
                INSERT INTO files (file_id, project, subfolder, filename, filepath, source, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """, (file_id, project, subfolder, filename, filepath, source, now))
        return self.get_file(file_id)

    def get_file(self, file_id: str) -> dict | None:
        with self._conn() as con:
            row = con.execute("SELECT * FROM files WHERE file_id = ?", (file_id,)).fetchone()
        return dict(row) if row else None

    def file_already_registered(self, filepath: str) -> bool:
        with self._conn() as con:
            row = con.execute(
                "SELECT file_id FROM files WHERE filepath = ? AND status != 'failed'", (filepath,)
            ).fetchone()
        return row is not None

    def update_file_status(self, file_id: str, status: str, error_message: str | None = None) -> None:
        now = datetime.utcnow().isoformat()
        with self._conn() as con:
            if status == "ready":
                con.execute(
                    "UPDATE files SET status = ?, ingested_at = ?, error_message = NULL WHERE file_id = ?",
                    (status, now, file_id),
                )
            elif status == "failed":
                con.execute(
                    "UPDATE files SET status = ?, error_message = ? WHERE file_id = ?",
                    (status, error_message, file_id),
                )
            else:
                con.execute("UPDATE files SET status = ? WHERE file_id = ?", (status, file_id))

    def list_files(self, project: str | None = None, subfolder: str | None = None, status: str | None = None) -> list[dict]:
        q = "SELECT * FROM files WHERE 1=1"
        args = []
        if project:
            q += " AND project = ?"
            args.append(project)
        if subfolder is not None:
            q += " AND subfolder = ?"
            args.append(subfolder)
        if status:
            q += " AND status = ?"
            args.append(status)
        q += " ORDER BY created_at DESC"
        with self._conn() as con:
            return [dict(row) for row in con.execute(q, args).fetchall()]

    def get_pending_files(self, project: str, subfolder: str | None = None) -> list[dict]:
        return self.list_files(project=project, subfolder=subfolder, status="pending")
