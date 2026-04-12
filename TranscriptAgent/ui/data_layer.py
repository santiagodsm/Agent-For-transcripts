from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional

import aiosqlite

from chainlit.data.base import BaseDataLayer
from chainlit.data.utils import queue_until_user_message
from chainlit.types import (
    Feedback,
    PageInfo,
    PaginatedResponse,
    Pagination,
    ThreadDict,
    ThreadFilter,
)
from chainlit.user import PersistedUser, User

if TYPE_CHECKING:
    from chainlit.element import Element, ElementDict
    from chainlit.step import StepDict

_DEFAULT_USER_ID = "local"
_DEFAULT_USER_IDENTIFIER = "local"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteDataLayer(BaseDataLayer):
    """Minimal SQLite-backed Chainlit data layer for local chat history."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)

    # ── DB setup ──────────────────────────────────────────────────────────────

    async def _init(self, db: aiosqlite.Connection) -> None:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                identifier TEXT UNIQUE NOT NULL,
                display_name TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS threads (
                id TEXT PRIMARY KEY,
                name TEXT,
                user_id TEXT,
                user_identifier TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                tags TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                deleted INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS steps (
                id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                parent_id TEXT,
                name TEXT,
                type TEXT,
                input TEXT,
                output TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT,
                start_time TEXT,
                end_time TEXT,
                is_error INTEGER NOT NULL DEFAULT 0,
                show_input TEXT,
                default_open INTEGER NOT NULL DEFAULT 0,
                language TEXT,
                icon TEXT,
                FOREIGN KEY (thread_id) REFERENCES threads(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS elements (
                id TEXT PRIMARY KEY,
                thread_id TEXT,
                name TEXT,
                type TEXT,
                url TEXT,
                content BLOB,
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS feedbacks (
                id TEXT PRIMARY KEY,
                step_id TEXT NOT NULL,
                thread_id TEXT,
                value INTEGER NOT NULL,
                comment TEXT,
                created_at TEXT NOT NULL
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_steps_thread ON steps(thread_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_elements_thread ON elements(thread_id)")
        await db.commit()

    async def _conn(self) -> aiosqlite.Connection:
        db = await aiosqlite.connect(self.db_path)
        db.row_factory = aiosqlite.Row
        await self._init(db)
        return db

    # ── Users ─────────────────────────────────────────────────────────────────

    async def get_user(self, identifier: str) -> Optional[PersistedUser]:
        async with await self._conn() as db:
            async with db.execute(
                "SELECT * FROM users WHERE identifier = ?", (identifier,)
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        return PersistedUser(
            id=row["id"],
            identifier=row["identifier"],
            display_name=row["display_name"],
            metadata=json.loads(row["metadata"]),
            createdAt=row["created_at"],
        )

    async def create_user(self, user: User) -> Optional[PersistedUser]:
        existing = await self.get_user(user.identifier)
        if existing:
            return existing
        user_id = str(uuid.uuid4())
        now = _now()
        async with await self._conn() as db:
            await db.execute(
                "INSERT INTO users (id, identifier, display_name, metadata, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, user.identifier, user.display_name, json.dumps(user.metadata), now),
            )
            await db.commit()
        return PersistedUser(
            id=user_id,
            identifier=user.identifier,
            display_name=user.display_name,
            metadata=user.metadata,
            createdAt=now,
        )

    # ── Threads ───────────────────────────────────────────────────────────────

    async def update_thread(
        self,
        thread_id: str,
        name: Optional[str] = None,
        user_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
        tags: Optional[List[str]] = None,
    ) -> None:
        async with await self._conn() as db:
            async with db.execute(
                "SELECT id FROM threads WHERE id = ?", (thread_id,)
            ) as cur:
                exists = await cur.fetchone()
            if exists:
                await db.execute(
                    """UPDATE threads
                       SET name = COALESCE(?, name),
                           user_id = COALESCE(?, user_id),
                           metadata = COALESCE(?, metadata),
                           tags = COALESCE(?, tags)
                       WHERE id = ?""",
                    (
                        name,
                        user_id,
                        json.dumps(metadata) if metadata is not None else None,
                        json.dumps(tags) if tags is not None else None,
                        thread_id,
                    ),
                )
            else:
                await db.execute(
                    """INSERT INTO threads (id, name, user_id, user_identifier, metadata, tags, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        thread_id,
                        name,
                        user_id,
                        _DEFAULT_USER_IDENTIFIER,
                        json.dumps(metadata or {}),
                        json.dumps(tags or []),
                        _now(),
                    ),
                )
            await db.commit()

    async def get_thread(self, thread_id: str) -> Optional[ThreadDict]:
        async with await self._conn() as db:
            async with db.execute(
                "SELECT * FROM threads WHERE id = ? AND deleted = 0", (thread_id,)
            ) as cur:
                row = await cur.fetchone()
            if not row:
                return None
            async with db.execute(
                "SELECT * FROM steps WHERE thread_id = ? ORDER BY created_at ASC", (thread_id,)
            ) as cur:
                step_rows = await cur.fetchall()
            async with db.execute(
                "SELECT * FROM elements WHERE thread_id = ?", (thread_id,)
            ) as cur:
                el_rows = await cur.fetchall()

        steps = [_row_to_step(r) for r in step_rows]
        elements = [_row_to_element(r) for r in el_rows]
        return _row_to_thread(row, steps=steps, elements=elements)

    async def get_thread_author(self, thread_id: str) -> str:
        async with await self._conn() as db:
            async with db.execute(
                "SELECT user_identifier FROM threads WHERE id = ?", (thread_id,)
            ) as cur:
                row = await cur.fetchone()
        return row["user_identifier"] if row and row["user_identifier"] else _DEFAULT_USER_IDENTIFIER

    async def delete_thread(self, thread_id: str) -> None:
        async with await self._conn() as db:
            await db.execute(
                "UPDATE threads SET deleted = 1 WHERE id = ?", (thread_id,)
            )
            await db.commit()

    async def list_threads(
        self, pagination: Pagination, filters: ThreadFilter
    ) -> PaginatedResponse[ThreadDict]:
        limit = pagination.first
        cursor = pagination.cursor  # thread id to start after

        conditions = ["deleted = 0"]
        params: list = []

        if filters.search:
            conditions.append("name LIKE ?")
            params.append(f"%{filters.search}%")

        where = " AND ".join(conditions)

        async with await self._conn() as db:
            if cursor:
                async with db.execute(
                    f"SELECT created_at FROM threads WHERE id = ?", (cursor,)
                ) as cur:
                    cursor_row = await cur.fetchone()
                if cursor_row:
                    conditions.append("created_at < ?")
                    params.append(cursor_row["created_at"])
                    where = " AND ".join(conditions)

            query = f"SELECT * FROM threads WHERE {where} ORDER BY created_at DESC LIMIT ?"
            async with db.execute(query, params + [limit + 1]) as cur:
                rows = await cur.fetchall()

        has_next = len(rows) > limit
        rows = rows[:limit]

        threads: List[ThreadDict] = []
        for row in rows:
            threads.append(_row_to_thread(row, steps=[], elements=[]))

        end_cursor = rows[-1]["id"] if rows else None
        return PaginatedResponse(
            pageInfo=PageInfo(
                hasNextPage=has_next,
                startCursor=rows[0]["id"] if rows else None,
                endCursor=end_cursor,
            ),
            data=threads,
        )

    # ── Steps ─────────────────────────────────────────────────────────────────

    @queue_until_user_message()
    async def create_step(self, step_dict: "StepDict") -> None:
        async with await self._conn() as db:
            await db.execute(
                """INSERT OR REPLACE INTO steps
                   (id, thread_id, parent_id, name, type, input, output, metadata,
                    created_at, start_time, end_time, is_error, show_input,
                    default_open, language, icon)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                _step_dict_to_row(step_dict),
            )
            await db.commit()

    @queue_until_user_message()
    async def update_step(self, step_dict: "StepDict") -> None:
        await self.create_step(step_dict)

    @queue_until_user_message()
    async def delete_step(self, step_id: str) -> None:
        async with await self._conn() as db:
            await db.execute("DELETE FROM steps WHERE id = ?", (step_id,))
            await db.commit()

    # ── Elements ──────────────────────────────────────────────────────────────

    @queue_until_user_message()
    async def create_element(self, element: "Element") -> None:
        async with await self._conn() as db:
            await db.execute(
                """INSERT OR REPLACE INTO elements
                   (id, thread_id, name, type, url, content, metadata, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    element.id,
                    element.thread_id,
                    element.name,
                    element.type,
                    getattr(element, "url", None),
                    getattr(element, "content", None),
                    json.dumps(getattr(element, "metadata", {})),
                    _now(),
                ),
            )
            await db.commit()

    async def get_element(self, thread_id: str, element_id: str) -> Optional["ElementDict"]:
        async with await self._conn() as db:
            async with db.execute(
                "SELECT * FROM elements WHERE thread_id = ? AND id = ?",
                (thread_id, element_id),
            ) as cur:
                row = await cur.fetchone()
        return _row_to_element(row) if row else None

    @queue_until_user_message()
    async def delete_element(self, element_id: str, thread_id: Optional[str] = None) -> None:
        async with await self._conn() as db:
            await db.execute("DELETE FROM elements WHERE id = ?", (element_id,))
            await db.commit()

    # ── Feedback ──────────────────────────────────────────────────────────────

    async def upsert_feedback(self, feedback: Feedback) -> str:
        feedback_id = feedback.id or str(uuid.uuid4())
        async with await self._conn() as db:
            await db.execute(
                """INSERT OR REPLACE INTO feedbacks
                   (id, step_id, thread_id, value, comment, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (feedback_id, feedback.forId, feedback.threadId, feedback.value, feedback.comment, _now()),
            )
            await db.commit()
        return feedback_id

    async def delete_feedback(self, feedback_id: str) -> bool:
        async with await self._conn() as db:
            await db.execute("DELETE FROM feedbacks WHERE id = ?", (feedback_id,))
            await db.commit()
        return True

    # ── Misc ──────────────────────────────────────────────────────────────────

    async def build_debug_url(self) -> str:
        return ""

    async def close(self) -> None:
        pass

    async def get_favorite_steps(self, user_id: str) -> List["StepDict"]:
        return []


# ── Helpers ───────────────────────────────────────────────────────────────────

def _step_dict_to_row(d: "StepDict") -> tuple:
    return (
        d.get("id", str(uuid.uuid4())),
        d.get("threadId", ""),
        d.get("parentId"),
        d.get("name"),
        d.get("type"),
        d.get("input", ""),
        d.get("output", ""),
        json.dumps(d.get("metadata") or {}),
        d.get("createdAt", _now()),
        d.get("start"),
        d.get("end"),
        1 if d.get("isError") else 0,
        str(d.get("showInput", "")) if d.get("showInput") is not None else None,
        1 if d.get("defaultOpen") else 0,
        d.get("language"),
        d.get("icon"),
    )


def _row_to_step(row) -> "StepDict":
    return {
        "id": row["id"],
        "threadId": row["thread_id"],
        "parentId": row["parent_id"],
        "name": row["name"],
        "type": row["type"],
        "input": row["input"] or "",
        "output": row["output"] or "",
        "metadata": json.loads(row["metadata"]),
        "createdAt": row["created_at"],
        "start": row["start_time"],
        "end": row["end_time"],
        "isError": bool(row["is_error"]),
        "showInput": row["show_input"],
        "defaultOpen": bool(row["default_open"]),
        "language": row["language"],
        "icon": row["icon"],
    }


def _row_to_element(row) -> "ElementDict":
    return {
        "id": row["id"],
        "threadId": row["thread_id"],
        "name": row["name"],
        "type": row["type"],
        "url": row["url"],
        "metadata": json.loads(row["metadata"]),
    }


def _row_to_thread(row, steps: list, elements: list) -> ThreadDict:
    return {
        "id": row["id"],
        "createdAt": row["created_at"],
        "name": row["name"],
        "userId": row["user_id"],
        "userIdentifier": row["user_identifier"],
        "tags": json.loads(row["tags"]) if row["tags"] else [],
        "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
        "steps": steps,
        "elements": elements,
    }
