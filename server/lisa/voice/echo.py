import asyncio
import math
import struct
from collections.abc import AsyncIterator

from lisa.voice.base import VoiceConnection, VoiceEvent, VoiceProvider


def _test_tone(duration_ms: int = 120, sample_rate: int = 24000) -> bytes:
    frames = int(sample_rate * duration_ms / 1000)
    samples = []
    for index in range(frames):
        envelope = min(1.0, index / 240, (frames - index) / 240)
        value = int(4000 * envelope * math.sin(2 * math.pi * 660 * index / sample_rate))
        samples.append(value)
    return struct.pack(f"<{len(samples)}h", *samples)


class EchoVoiceConnection(VoiceConnection):
    def __init__(self) -> None:
        self._queue: asyncio.Queue[VoiceEvent | None] = asyncio.Queue()
        self._buffer = bytearray()
        self._closed = False

    async def send_audio(self, pcm: bytes) -> None:
        if self._closed or not pcm:
            return
        self._buffer.extend(pcm)
        if len(self._buffer) < 3200:
            return
        self._buffer.clear()
        await self._queue.put(
            VoiceEvent(kind="transcript", source="user", text="Voice audio received")
        )
        await self._queue.put(VoiceEvent(kind="audio", data=_test_tone()))
        await self._queue.put(
            VoiceEvent(kind="transcript", source="model", text="Echo: voice test")
        )

    async def set_muted(self, muted: bool) -> None:
        await self._queue.put(VoiceEvent(kind="status", detail="muted" if muted else "unmuted"))

    async def interrupt(self) -> None:
        await self._queue.put(VoiceEvent(kind="interrupted"))

    async def events(self) -> AsyncIterator[VoiceEvent]:
        while True:
            event = await self._queue.get()
            if event is None:
                break
            yield event

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._queue.put(None)


class EchoVoiceProvider(VoiceProvider):
    name = "echo"

    async def open(self, system_prompt: str) -> VoiceConnection:
        del system_prompt
        return EchoVoiceConnection()
