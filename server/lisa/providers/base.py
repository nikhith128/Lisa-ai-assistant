from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal

ChatRole = Literal["user", "assistant"]


@dataclass(slots=True)
class ChatMessage:
    role: ChatRole
    text: str


class TextProvider(ABC):
    name: str

    @property
    def configured(self) -> bool:
        return True

    @abstractmethod
    async def generate(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> str:
        """Generate a complete text reply."""

    @abstractmethod
    async def stream(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        """Yield reply text chunks as they arrive."""


class ProviderConfigurationError(RuntimeError):
    """Raised when a provider is selected but cannot be configured."""
