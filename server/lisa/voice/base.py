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
    "tool_call",
]


@dataclass(slots=True)
class VoiceEvent:
    kind: VoiceEventKind
    data: bytes | None = None
    source: Literal["user", "model"] | None = None
    text: str | None = None
    final: bool = True
    detail: str | None = None
    call_id: str | None = None
    tool_name: str | None = None
    tool_args: dict | None = None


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

    async def send_tool_result(
        self,
        *,
        call_id: str,
        name: str,
        result: dict,
        is_error: bool = False,
    ) -> None:
        """Return a tool execution result to the provider (optional)."""
        del call_id, name, result, is_error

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
