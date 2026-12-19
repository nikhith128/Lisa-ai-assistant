from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal

VoiceEventKind = Literal[
    "audio",
    "transcript",
    "interrupted",
    "requires_reconnection",
    "status",
    "error",
]


@dataclass(slots=True)
class VoiceEvent:
    kind: VoiceEventKind
    data: bytes | None = None
    source: Literal["user", "model"] | None = None
    text: str | None = None
    final: bool = True
    detail: str | None = None


class VoiceConnection(ABC):
    @abstractmethod
    async def send_audio(self, pcm: bytes) -> None:
        """Send 16 kHz mono PCM16 audio to the provider."""

    @abstractmethod
    async def set_muted(self, muted: bool) -> None:
        """Pause/resume microphone ingestion."""

    @abstractmethod
    async def interrupt(self) -> None:
        """Interrupt assistant output."""

    @abstractmethod
    def events(self) -> AsyncIterator[VoiceEvent]:
        """Yield provider events until the connection closes."""

    @abstractmethod
    async def close(self) -> None:
        """Release provider resources."""


class VoiceProvider(ABC):
    name: str

    @property
    def configured(self) -> bool:
        return True

    @abstractmethod
    async def open(self, system_prompt: str) -> VoiceConnection:
        """Open a new voice session."""
