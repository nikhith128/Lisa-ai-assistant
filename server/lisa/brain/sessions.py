import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from lisa.providers.base import ChatMessage


@dataclass(slots=True)
class ChatSession:
    id: uuid.UUID
    messages: list[ChatMessage] = field(default_factory=list)


class SessionStore:
    """In-memory session store for Phase 2.

    Phase 8 replaces this with a Postgres-backed store while keeping this interface.
    """

    def __init__(self) -> None:
        self._sessions: dict[uuid.UUID, ChatSession] = {}
        self._lock = asyncio.Lock()

    async def get_or_create(self, session_id: uuid.UUID | None = None) -> ChatSession:
        async with self._lock:
            key = session_id or uuid.uuid4()
            if key not in self._sessions:
                self._sessions[key] = ChatSession(id=key)
            return self._sessions[key]

    async def append(self, session_id: uuid.UUID, messages: Sequence[ChatMessage]) -> None:
        async with self._lock:
            session = self._sessions[session_id]
            session.messages.extend(messages)

    async def transcript(self, session_id: uuid.UUID) -> list[ChatMessage] | None:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            return list(session.messages)
