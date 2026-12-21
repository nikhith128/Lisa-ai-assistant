import asyncio
import base64
import contextlib
import logging
import os
from collections.abc import AsyncIterator

from google import genai

from lisa.voice.base import VoiceConnection, VoiceEvent, VoiceProvider

logger = logging.getLogger("uvicorn.error")


class GeminiLiveConnection(VoiceConnection):
    def __init__(
        self,
        client: genai.Client,
        interaction_id: str,
        receive_timeout: float = 30.0,
    ) -> None:
        self.client = client
        self.interaction_id = interaction_id
        self.receive_timeout = receive_timeout
        self._queue: asyncio.Queue[VoiceEvent | None] = asyncio.Queue()
        self._transcripts: dict[str, tuple[str, list[str]]] = {}
        self._ctx: object | None = None
        self._session: object | None = None
        self._closed = False
        self._receiver: asyncio.Task[None] | None = None
        self._audio_out_chunks = 0
        self._audio_out_bytes = 0

    async def start(self) -> None:
        await self._connect()
        self._receiver = asyncio.create_task(self._receive_loop())

    async def _connect(self) -> None:
        self._ctx = self.client.aio.interactions.connect(
            self.interaction_id,
            api_version="v1beta",
            timeout=self.receive_timeout,
        )
        enter = getattr(self._ctx, "__aenter__", None)
        if enter is None:
            raise RuntimeError("Gemini Live SDK connection context is unavailable.")
        self._session = await enter()

    async def _disconnect(self) -> None:
        session = self._session
        ctx = self._ctx
        if session is not None:
            with contextlib.suppress(Exception):
                detach = getattr(session, "detach", None)
                if detach is not None:
                    await detach()
        if ctx is not None:
            with contextlib.suppress(Exception):
                exit_ctx = getattr(ctx, "__aexit__", None)
                if exit_ctx is not None:
                    await exit_ctx(None, None, None)
        self._session = None
        self._ctx = None

    async def _reconnect(self) -> None:
        await self._queue.put(
            VoiceEvent(kind="status", detail="reconnecting")
        )
        await self._disconnect()
        await self._connect()
        await self._queue.put(VoiceEvent(kind="status", detail="reconnected"))

    async def _receive_loop(self) -> None:
        while not self._closed:
            session = self._session
            if session is None:
                break
            try:
                async for event in session.receive():
                    if self._closed:
                        return
                    await self._handle_event(event)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - provider failures reach UI as events
                await self._queue.put(VoiceEvent(kind="error", detail=str(exc)))
                break

    async def _handle_event(self, event: object) -> None:
        event_type = getattr(event, "event_type", None)

        if event_type == "output.audio.append":
            data = getattr(event, "data", None)
            if data:
                pcm = base64.b64decode(data) if isinstance(data, str) else bytes(data)
                self._audio_out_chunks += 1
                self._audio_out_bytes += len(pcm)
                if self._audio_out_chunks == 1 or self._audio_out_chunks % 10 == 0:
                    logger.info(
                        "gemini live audio out chunks=%d bytes=%d",
                        self._audio_out_chunks,
                        self._audio_out_bytes,
                    )
                await self._queue.put(VoiceEvent(kind="audio", data=pcm))
            return

        logger.info("gemini live event=%s", event_type)

        if event_type == "output.transcript.start":
            transcript_id = getattr(event, "transcript_id", "default")
            source = getattr(event, "source", "model") or "model"
            self._transcripts[transcript_id] = (source, [])
            return

        if event_type == "output.transcript.delta":
            transcript_id = getattr(event, "transcript_id", "default")
            text = getattr(event, "text", None)
            if text and transcript_id in self._transcripts:
                source, parts = self._transcripts[transcript_id]
                parts.append(text)
                await self._queue.put(
                    VoiceEvent(kind="transcript", source=source, text=text, final=False)
                )
            return

        if event_type == "output.transcript.stop":
            transcript_id = getattr(event, "transcript_id", "default")
            entry = self._transcripts.pop(transcript_id, None)
            if entry:
                source, parts = entry
                await self._queue.put(
                    VoiceEvent(
                        kind="transcript",
                        source=source,
                        text="".join(parts),
                        final=True,
                    )
                )
            return

        if event_type == "output.interrupted":
            await self._queue.put(VoiceEvent(kind="interrupted"))
            return

        if event_type == "interaction.requires_reconnection":
            await self._reconnect()
            return

        if event_type == "interaction.status_update":
            status = getattr(event, "status", None)
            await self._queue.put(VoiceEvent(kind="status", detail=str(status)))
            return

        if event_type == "function_call":
            call_id = getattr(event, "call_id", None) or ""
            tool_name = getattr(event, "name", None) or ""
            raw_args = getattr(event, "arguments", None)
            tool_args = dict(raw_args) if isinstance(raw_args, dict) else {}
            logger.info("gemini live tool_call name=%s call_id=%s args=%s", tool_name, call_id, tool_args)
            await self._queue.put(
                VoiceEvent(
                    kind="tool_call",
                    call_id=call_id,
                    tool_name=tool_name,
                    tool_args=tool_args,
                )
            )
            return

        if event_type == "error":
            detail = getattr(event, "error", None) or str(event)
            await self._queue.put(VoiceEvent(kind="error", detail=str(detail)))

    async def send_audio(self, pcm: bytes) -> None:
        session = self._session
        if self._closed or session is None or not pcm:
            return
        await session.send(
            {
                "event_type": "input.audio.append",
                "data": base64.b64encode(pcm).decode("ascii"),
            }
        )

    async def set_muted(self, muted: bool) -> None:
        session = self._session
        if self._closed or session is None:
            return
        if muted:
            await session.send({"event_type": "input.audio.stop"})
        await self._queue.put(
            VoiceEvent(kind="status", detail="muted" if muted else "unmuted")
        )

    async def interrupt(self) -> None:
        session = self._session
        if self._closed or session is None:
            return
        with contextlib.suppress(Exception):
            await session.send({"event_type": "interaction.cancel"})
        await self._queue.put(VoiceEvent(kind="interrupted"))

    async def send_tool_result(
        self,
        *,
        call_id: str,
        name: str,
        result: dict,
        is_error: bool = False,
    ) -> None:
        session = self._session
        if self._closed or session is None:
            return
        await session.send(
            {
                "event_type": "function_result",
                "call_id": call_id,
                "name": name,
                "result": result,
                "is_error": is_error,
            }
        )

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
        if self._receiver is not None:
            self._receiver.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._receiver
        session = self._session
        if session is not None:
            with contextlib.suppress(Exception):
                complete = getattr(session, "complete", None)
                if complete is not None:
                    await complete()
                else:
                    await session.send({"event_type": "interaction.complete"})
        await self._disconnect()
        await self._queue.put(None)


LIVE_TOOLS: list[dict] = [
    {
        "type": "function",
        "name": "avatar_gesture",
        "description": (
            "Move Lisa's 3D avatar head/hands or change facial expression. "
            "Call this immediately when the user asks you to nod, shake your head, wave, shrug, smile, or look surprised."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "gesture": {
                    "type": "string",
                    "enum": ["nod", "shake", "wave", "shrug"],
                    "description": "Head or hand gesture to perform.",
                },
                "expression": {
                    "type": "string",
                    "enum": ["neutral", "happy", "sad", "relaxed", "surprised", "thinking"],
                    "description": "Optional facial expression to display.",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "open_app",
        "description": (
            "Open any safe installed Windows desktop application (understands shorthand like "
            "'wp'/'wa' for whatsapp, 'spot' for spotify, 'dc' for discord, 'calc'/'calci' for calculator, "
            "'vs' for vscode, 'chrome', 'edge', 'notepad', 'paint', 'explorer', etc.)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Common name or shorthand of the application to open.",
                }
            },
            "required": ["name"],
        },
    },
    {
        "type": "function",
        "name": "open_url",
        "description": (
            "Open an allowlisted website in Chrome (supports shorthand like yt/youtube, "
            "ig/insta/instagram, fb/facebook, gh/github, gm/gmail, chatgpt, reddit, netflix, google)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Full http/https URL to open.",
                }
            },
            "required": ["url"],
        },
    },
    {
        "type": "function",
        "name": "play_youtube",
        "description": "Search YouTube and open the top matching song or video directly in Chrome.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Song, artist, or video search query (use 'popular music' if unspecified).",
                }
            },
            "required": ["query"],
        },
    },
]


class GeminiLiveVoiceProvider(VoiceProvider):
    name = "gemini"

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        voice_name: str = "Fola",
        language: str = "en-US",
        thinking_level: str = "low",
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.voice_name = voice_name
        self.language = language
        self.thinking_level = thinking_level
        self._client: genai.Client | None = None

    @property
    def configured(self) -> bool:
        return bool(
            self.api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
        )

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            if not self.configured:
                raise RuntimeError(
                    "GEMINI_API_KEY is not set. Set it in .env or use LISA_VOICE_PROVIDER=echo."
                )
            key = self.api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
            self._client = genai.Client(
                api_key=key,
                http_options={"api_version": "v1beta"},
            )
        return self._client

    async def open(self, system_prompt: str) -> VoiceConnection:
        interaction = await self.client.aio.interactions.create(
            model=self.model,
            store=False,
            system_instruction=system_prompt,
            tools=LIVE_TOOLS,
            generation_config={
                "thinking_level": self.thinking_level,
                "speech_config": [{"voice": self.voice_name, "language": self.language}],
                "audio_config": {
                    "input_stream": "audio/pcm;rate=16000",
                    "vad_mode": "auto",
                },
            },
            api_version="v1beta",
        )
        connection = GeminiLiveConnection(self.client, interaction.id)
        await connection.start()
        return connection
