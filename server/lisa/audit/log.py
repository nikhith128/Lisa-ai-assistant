from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lisa.memory.store import redact_sensitive


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _sanitize_args(args: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in args.items():
        if isinstance(value, str):
            redacted, _ = redact_sensitive(value[:500])
            safe[key] = redacted
        else:
            safe[key] = value
    return safe


class AuditLog:
    """Append-only SQLite audit log for tool requests and outcomes."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    at TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    status TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    summary TEXT NOT NULL
                )
                """
            )

    def close(self) -> None:
        self._conn.close()

    async def record(
        self,
        *,
        tool: str,
        risk: str,
        status: str,
        args: dict[str, Any],
        summary: str,
    ) -> dict[str, Any]:
        at = _now_iso()
        safe_args = _sanitize_args(args)
        safe_summary, _ = redact_sensitive(summary[:500])
        async with self._lock:
            with self._conn:
                cursor = self._conn.execute(
                    """
                    INSERT INTO audit_log (at, tool, risk, status, args_json, summary)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (at, tool, risk, status, json.dumps(safe_args), safe_summary),
                )
                row_id = cursor.lastrowid
        return {
            "id": row_id,
            "at": at,
            "tool": tool,
            "risk": risk,
            "status": status,
            "args": safe_args,
            "summary": safe_summary,
        }

    async def list_recent(self, limit: int = 100) -> list[dict[str, Any]]:
        async with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        entries: list[dict[str, Any]] = []
        for row in rows:
            entries.append(
                {
                    "id": row["id"],
                    "at": row["at"],
                    "tool": row["tool"],
                    "risk": row["risk"],
                    "status": row["status"],
                    "args": json.loads(row["args_json"]),
                    "summary": row["summary"],
                }
            )
        return entries
