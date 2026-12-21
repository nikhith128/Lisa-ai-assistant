from collections.abc import AsyncIterator
from dataclasses import dataclass

from lisa.brain.sessions import ChatSession, SessionStore
from lisa.memory.store import MemoryRecord, MemoryStore, extract_candidate_memories
from lisa.providers.base import ChatMessage, TextProvider


@dataclass(slots=True)
class VisualCue:
    """Coarse, opt-in on-device visual hint (never raw frames)."""

    label: str
    confidence: float = 0.0

    def to_prompt_note(self) -> str | None:
        cleaned = " ".join(self.label.strip().split())[:80]
        if not cleaned:
            return None
        capped = max(0.0, min(0.65, float(self.confidence)))
        if capped < 0.2:
            return None
        return (
            f"Optional visual cue (confidence {capped:.2f}, may be wrong): {cleaned}. "
            "Never assert the user's emotion as fact; if relevant, ask gently."
        )


class BrainService:
    """AI brain: persona + memory retrieval + visual cue guidance + provider + sessions."""

    def __init__(
        self,
        provider: TextProvider,
        system_prompt: str,
        sessions: SessionStore | None = None,
        memory_store: MemoryStore | None = None,
    ) -> None:
        self.provider = provider
        self.system_prompt = system_prompt
        self.sessions = sessions or SessionStore()
        self.memory_store = memory_store

    @property
    def provider_name(self) -> str:
        return self.provider.name

    async def _build_context_prompt(
        self,
        user_text: str,
        visual_cue: VisualCue | None = None,
        extra_context: str | None = None,
    ) -> tuple[str, list[MemoryRecord]]:
        parts = [self.system_prompt]
        used_memories: list[MemoryRecord] = []
        if self.memory_store is not None:
            used_memories = await self.memory_store.retrieve(user_text, limit=5)
            if used_memories:
                mem_lines = [f"- ({item.category}) {item.content}" for item in used_memories]
                parts.append("Relevant saved memories about the user:\n" + "\n".join(mem_lines))
        if visual_cue is not None:
            note = visual_cue.to_prompt_note()
            if note:
                parts.append(note)
        if extra_context:
            parts.append(extra_context)
        return "\n\n".join(parts), used_memories

    async def _maybe_extract_memories(self, user_text: str) -> list[MemoryRecord]:
        if self.memory_store is None:
            return []
        saved: list[MemoryRecord] = []
        for category, content in extract_candidate_memories(user_text):
            record, _ = await self.memory_store.add_memory(
                content=content,
                category=category,
                source="auto",
            )
            saved.append(record)
        return saved

    async def respond(
        self,
        session: ChatSession,
        text: str,
        *,
        visual_cue: VisualCue | None = None,
        extra_context: str | None = None,
    ) -> str:
        user_text = self._validate(text)
        prompt, _ = await self._build_context_prompt(
            user_text,
            visual_cue=visual_cue,
            extra_context=extra_context,
        )
        history = [*session.messages, ChatMessage(role="user", text=user_text)]
        reply = (await self.provider.generate(history, prompt)).strip()
        await self.sessions.append(
            session.id,
            [
                ChatMessage(role="user", text=user_text),
                ChatMessage(role="assistant", text=reply),
            ],
        )
        await self._maybe_extract_memories(user_text)
        return reply

    async def respond_stream(
        self,
        session: ChatSession,
        text: str,
        *,
        visual_cue: VisualCue | None = None,
        extra_context: str | None = None,
    ) -> AsyncIterator[str]:
        user_text = self._validate(text)
        prompt, _ = await self._build_context_prompt(
            user_text,
            visual_cue=visual_cue,
            extra_context=extra_context,
        )
        history = [*session.messages, ChatMessage(role="user", text=user_text)]
        await self.sessions.append(session.id, [ChatMessage(role="user", text=user_text)])

        chunks: list[str] = []
        async for chunk in self.provider.stream(history, prompt):
            if chunk:
                chunks.append(chunk)
                yield chunk

        reply = "".join(chunks).strip()
        await self.sessions.append(
            session.id,
            [ChatMessage(role="assistant", text=reply)],
        )
        await self._maybe_extract_memories(user_text)

    @staticmethod
    def _validate(text: str) -> str:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        if len(cleaned) > 8000:
            raise ValueError("Message is too long.")
        return cleaned
