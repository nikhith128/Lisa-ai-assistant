from collections.abc import AsyncIterator, Sequence

from lisa.providers.base import ChatMessage, TextProvider


class EchoTextProvider(TextProvider):
    """Deterministic local provider for UI development and tests."""

    name = "echo"

    async def generate(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> str:
        del system_prompt
        if not messages:
            return ""
        return f"Echo: {messages[-1].text}"

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        reply = await self.generate(messages, system_prompt)
        for word in reply.split(" "):
            yield word + " "
