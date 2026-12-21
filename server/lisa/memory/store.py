from __future__ import annotations

import asyncio
import math
import re
import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from lisa.providers.base import ChatMessage

if TYPE_CHECKING:
    from lisa.brain.sessions import ChatSession

_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
        "has", "have", "i", "in", "is", "it", "me", "my", "of", "on", "or",
        "so", "that", "the", "this", "to", "was", "were", "what", "with", "you",
        "your",
    }
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("api_key", re.compile(r"\b(?:AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z\-_]{16,}|ghp_[0-9A-Za-z]{20,}|xox[baprs]-[0-9A-Za-z\-]{10,})\b")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[0-9A-Za-z\-_.=]{16,}")),
    ("secret_assignment", re.compile(r"(?i)\b(api[_\s-]?key|password|passwd|secret|token|pin)\s*[:=]\s*\S+")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("card_number", re.compile(r"\b(?:\d[ -]*?){13,19}\b")),
)

_EXTRACTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("explicit", re.compile(r"(?i)\b(?:please\s+)?remember\s+(?:that\s+)?(.+)")),
    ("profile", re.compile(r"(?i)\bmy\s+name\s+is\s+([A-Za-z][A-Za-z '\-]{0,40})")),
    ("preference", re.compile(r"(?i)\bi\s+(?:really\s+)?(?:prefer|like|love|enjoy)\s+(.{3,120})")),
    ("project", re.compile(r"(?i)\bi(?:'m|\s+am)\s+working\s+on\s+(.{3,120})")),
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) > 1 and tok not in _STOPWORDS
    }


def redact_sensitive(text: str) -> tuple[str, bool]:
    """Redact credentials, tokens, and PII-like patterns before saving memory."""
    redacted = text
    changed = False
    for label, pattern in _SECRET_PATTERNS:
        updated, count = pattern.subn(f"[REDACTED:{label}]", redacted)
        if count:
            redacted = updated
            changed = True
    return redacted, changed


def extract_candidate_memories(user_text: str) -> list[tuple[str, str]]:
    """Extract safe, explicit user preferences/facts from a message."""
    cleaned = user_text.strip()
    if not cleaned or len(cleaned) < 6:
        return []
    lower = cleaned.lower()
    if lower.startswith(("forget ", "delete memory", "don't remember", "do not remember")):
        return []

    found: list[tuple[str, str]] = []
    for category, pattern in _EXTRACTION_RULES:
        match = pattern.search(cleaned)
        if not match:
            continue
        snippet = match.group(1).strip().rstrip(".!? ")
        if not snippet or len(snippet) < 3:
            continue
        if category == "profile":
            content = f"User's name is {snippet}."
        elif category == "preference":
            content = f"User prefers/likes {snippet}."
        elif category == "project":
            content = f"User is working on {snippet}."
        else:
            content = snippet[0].upper() + snippet[1:]
            if not content.endswith((".", "!", "?")):
                content += "."

        safe_content, had_secret = redact_sensitive(content)
        if had_secret:
            # Skip auto-storing secrets even in redacted form.
            continue
        found.append((category, safe_content[:300]))
    return found


@dataclass(slots=True)
class MemoryRecord:
    id: str
    category: str
    content: str
    source: str
    created_at: str
    updated_at: str
    score: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "content": self.content,
            "source": self.source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class MemoryStore:
    """Local SQLite-backed store for sessions, transcripts, and long-term memory."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    provider TEXT NOT NULL DEFAULT 'gemini',
                    summary TEXT
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_turns_session ON turns(session_id, id);
                CREATE INDEX IF NOT EXISTS idx_memories_updated ON memories(updated_at DESC);
                """
            )

    def close(self) -> None:
        self._conn.close()

    # ---- memory CRUD & retrieval ----

    async def add_memory(
        self,
        content: str,
        category: str = "note",
        source: str = "user",
    ) -> tuple[MemoryRecord, bool]:
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty.")
        safe_content, redacted = redact_sensitive(cleaned[:1000])
        now = _now_iso()
        async with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM memories WHERE lower(content) = lower(?) LIMIT 1",
                (safe_content,),
            ).fetchone()
            if existing is not None:
                return self._row_to_memory(existing), redacted
            record_id = str(uuid.uuid4())
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO memories (id, category, content, source, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (record_id, category.strip() or "note", safe_content, source, now, now),
                )
            return (
                MemoryRecord(
                    id=record_id,
                    category=category.strip() or "note",
                    content=safe_content,
                    source=source,
                    created_at=now,
                    updated_at=now,
                ),
                redacted,
            )

    async def list_memories(self, query: str | None = None, limit: int = 100) -> list[MemoryRecord]:
        async with self._lock:
            if query and query.strip():
                like = f"%{query.strip()}%"
                rows = self._conn.execute(
                    """
                    SELECT * FROM memories
                    WHERE content LIKE ? OR category LIKE ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (like, like, max(1, min(limit, 500))),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?",
                    (max(1, min(limit, 500)),),
                ).fetchall()
            return [self._row_to_memory(row) for row in rows]

    async def update_memory(
        self,
        memory_id: str,
        content: str | None = None,
        category: str | None = None,
    ) -> MemoryRecord | None:
        async with self._lock:
            row = self._conn.execute(
                "SELECT * FROM memories WHERE id = ?",
                (memory_id,),
            ).fetchone()
            if row is None:
                return None
            new_content = row["content"]
            if content is not None:
                cleaned = content.strip()
                if not cleaned:
                    raise ValueError("Memory content cannot be empty.")
                new_content, _ = redact_sensitive(cleaned[:1000])
            new_category = (category.strip() or row["category"]) if category is not None else row["category"]
            now = _now_iso()
            with self._conn:
                self._conn.execute(
                    "UPDATE memories SET content = ?, category = ?, updated_at = ? WHERE id = ?",
                    (new_content, new_category, now, memory_id),
                )
            updated = self._conn.execute(
                "SELECT * FROM memories WHERE id = ?",
                (memory_id,),
            ).fetchone()
            return self._row_to_memory(updated) if updated else None

    async def delete_memory(self, memory_id: str) -> bool:
        async with self._lock:
            with self._conn:
                cursor = self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            return cursor.rowcount > 0

    async def forget_matching(self, query: str) -> int:
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Forget query cannot be empty.")
        like = f"%{cleaned}%"
        async with self._lock:
            with self._conn:
                cursor = self._conn.execute(
                    "DELETE FROM memories WHERE lower(content) LIKE lower(?) OR lower(category) LIKE lower(?)",
                    (like, like),
                )
            return cursor.rowcount

    async def export_all(self) -> dict:
        async with self._lock:
            memories = [
                self._row_to_memory(row).to_dict()
                for row in self._conn.execute(
                    "SELECT * FROM memories ORDER BY created_at ASC"
                ).fetchall()
            ]
            sessions = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT * FROM sessions ORDER BY started_at ASC"
                ).fetchall()
            ]
            turns = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT * FROM turns ORDER BY id ASC"
                ).fetchall()
            ]
        return {
            "exported_at": _now_iso(),
            "memories": memories,
            "sessions": sessions,
            "turns": turns,
        }

    async def retrieve(self, query: str, limit: int = 5) -> list[MemoryRecord]:
        q_tokens = _tokenize(query)
        async with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM memories ORDER BY updated_at DESC LIMIT 200"
            ).fetchall()
        scored: list[MemoryRecord] = []
        for idx, row in enumerate(rows):
            record = self._row_to_memory(row)
            m_tokens = _tokenize(f"{record.category} {record.content}")
            overlap = len(q_tokens & m_tokens)
            recency_boost = 0.25 / (1.0 + idx * 0.2)
            # Cosine-like normalized overlap so short notes aren't penalized.
            denom = math.sqrt(max(1, len(q_tokens) * len(m_tokens)))
            sim = overlap / denom if overlap else 0.0
            score = sim + (recency_boost if overlap or record.category == "profile" else 0.0)
            if score > 0.0:
                record.score = round(score, 4)
                scored.append(record)
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:limit]

    # ---- session / transcript persistence ----

    async def list_sessions(self, limit: int = 50) -> list[dict]:
        async with self._lock:
            rows = self._conn.execute(
                """
                SELECT s.id, s.started_at, s.provider, s.summary,
                       COUNT(t.id) AS turn_count
                FROM sessions s
                LEFT JOIN turns t ON t.session_id = s.id
                GROUP BY s.id
                ORDER BY s.started_at DESC
                LIMIT ?
                """,
                (max(1, min(limit, 200)),),
            ).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def _row_to_memory(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            id=row["id"],
            category=row["category"],
            content=row["content"],
            source=row["source"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class PersistentSessionStore:
    """Drop-in replacement for SessionStore backed by MemoryStore SQLite tables."""

    def __init__(self, store: MemoryStore, provider: str = "gemini") -> None:
        self.store = store
        self.provider = provider

    async def get_or_create(self, session_id: uuid.UUID | None = None) -> ChatSession:
        from lisa.brain.sessions import ChatSession

        key = session_id or uuid.uuid4()
        key_str = str(key)
        async with self.store._lock:
            row = self.store._conn.execute(
                "SELECT id FROM sessions WHERE id = ?",
                (key_str,),
            ).fetchone()
            if row is None:
                with self.store._conn:
                    self.store._conn.execute(
                        "INSERT INTO sessions (id, started_at, provider, summary) VALUES (?, ?, ?, NULL)",
                        (key_str, _now_iso(), self.provider),
                    )
                return ChatSession(id=key, messages=[])
            turns = self.store._conn.execute(
                "SELECT role, text FROM turns WHERE session_id = ? ORDER BY id ASC",
                (key_str,),
            ).fetchall()
            return ChatSession(
                id=key,
                messages=[ChatMessage(role=row["role"], text=row["text"]) for row in turns],
            )

    async def append(self, session_id: uuid.UUID, messages: Sequence[ChatMessage]) -> None:
        key_str = str(session_id)
        now = _now_iso()
        async with self.store._lock:
            with self.store._conn:
                self.store._conn.execute(
                    "INSERT OR IGNORE INTO sessions (id, started_at, provider, summary) VALUES (?, ?, ?, NULL)",
                    (key_str, now, self.provider),
                )
                self.store._conn.executemany(
                    "INSERT INTO turns (session_id, role, text, at) VALUES (?, ?, ?, ?)",
                    [(key_str, msg.role, msg.text, now) for msg in messages],
                )

    async def transcript(self, session_id: uuid.UUID) -> list[ChatMessage] | None:
        key_str = str(session_id)
        async with self.store._lock:
            exists = self.store._conn.execute(
                "SELECT 1 FROM sessions WHERE id = ?",
                (key_str,),
            ).fetchone()
            if exists is None:
                return None
            turns = self.store._conn.execute(
                "SELECT role, text FROM turns WHERE session_id = ? ORDER BY id ASC",
                (key_str,),
            ).fetchall()
            return [ChatMessage(role=row["role"], text=row["text"]) for row in turns]
