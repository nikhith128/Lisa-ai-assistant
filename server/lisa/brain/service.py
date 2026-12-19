from collections.abc import AsyncIterator

from lisa.brain.sessions import ChatSession, SessionStore
from lisa.providers.base import ChatMessage, TextProvider


class BrainService:
    """Phase 2 AI brain: persona + provider + session transcript."""

    def __init__(
        self,
        provider: TextProvider,
        system_prompt: str,
        sessions: SessionStore | None = None,
    ) -> None:
        self.provider = provider
        self.system_prompt = system_prompt
        self.sessions = sessions or SessionStore()

    @property
    def provider_name(self) -> str:
        return self.provider.name

    async def respond(self, session: ChatSession, text: str) -> str:
        user_text = self._validate(text)
        history = [*session.messages, ChatMessage(role="user", text=user_text)]
        reply = (await self.provider.generate(history, self.system_prompt)).strip()
        await self.sessions.append(
            session.id,
            [
                ChatMessage(role="user", text=user_text),
                ChatMessage(role="assistant", text=reply),
            ],
        )
        return reply

    async def respond_stream(self, session: ChatSession, text: str) -> AsyncIterator[str]:
        user_text = self._validate(text)
        history = [*session.messages, ChatMessage(role="user", text=user_text)]
        await self.sessions.append(session.id, [ChatMessage(role="user", text=user_text)])

        chunks: list[str] = []
        async for chunk in self.provider.stream(history, self.system_prompt):
            if chunk:
                chunks.append(chunk)
                yield chunk

        reply = "".join(chunks).strip()
        await self.sessions.append(
            session.id,
            [ChatMessage(role="assistant", text=reply)],
        )

    @staticmethod
    def _validate(text: str) -> str:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        if len(cleaned) > 8000:
            raise ValueError("Message is too long.")
        return cleaned
