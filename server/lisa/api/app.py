import asyncio
import json
import uuid

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.websockets import WebSocketDisconnected

from lisa.brain import BrainService, load_persona
from lisa.brain.sessions import SessionStore
from lisa.providers.base import ProviderConfigurationError
from lisa.providers.factory import build_text_provider
from lisa.settings import Settings
from lisa.settings import settings as default_settings
from lisa.voice import VoiceConnection, VoiceEvent, build_voice_provider


class ChatRequest(BaseModel):
    session_id: uuid.UUID | None = None
    text: str = Field(min_length=1, max_length=8000)


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    reply: str
    provider: str


def create_app(
    *,
    config: Settings | None = None,
    brain: BrainService | None = None,
    voice_provider=None,
) -> FastAPI:
    config = config or default_settings
    if brain is None:
        persona = load_persona(config.persona_path)
        brain = BrainService(
            provider=build_text_provider(config),
            system_prompt=persona.system_prompt,
            sessions=SessionStore(),
        )
    if voice_provider is None:
        voice_provider = build_voice_provider(config)

    app = FastAPI(title=config.app_name, version="0.3.0")
    app.state.brain = brain
    app.state.config = config
    app.state.voice_provider = voice_provider

    # Dev-mode CORS for Vite; Electron renderer will be tightened later.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict:
        return {
            "ok": True,
            "name": "lisa",
            "service": "backend",
            "provider": brain.provider_name,
            "provider_configured": brain.provider.configured,
            "text_model": (
                config.gemini_text_model
                if brain.provider_name == "gemini"
                else None
            ),
            "voice_provider": voice_provider.name,
            "voice_configured": voice_provider.configured,
            "live_model": (
                config.gemini_live_model
                if voice_provider.name == "gemini"
                else None
            ),
        }

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        session = await brain.sessions.get_or_create(request.session_id)
        try:
            reply = await brain.respond(session, request.text)
        except ProviderConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ChatResponse(
            session_id=session.id,
            reply=reply,
            provider=brain.provider_name,
        )

    @app.get("/api/sessions/{session_id}/transcript")
    async def transcript(session_id: uuid.UUID) -> dict:
        messages = await brain.sessions.transcript(session_id)
        if messages is None:
            return {"session_id": session_id, "messages": []}
        return {
            "session_id": session_id,
            "messages": [
                {"role": message.role, "text": message.text} for message in messages
            ],
        }

    @app.websocket("/ws/session")
    async def ws_session(websocket: WebSocket) -> None:
        token = websocket.query_params.get("token")
        # Basic dev guard; Phase 10/Electron will harden auth/origin checks.
        if token != config.session_token:
            await websocket.close(code=4401)
            return

        await websocket.accept()

        send_lock = asyncio.Lock()
        voice_connection: VoiceConnection | None = None
        voice_task: asyncio.Task[None] | None = None
        muted = False
        voice_failed = False
        session_id: uuid.UUID | None = None

        async def send_json(payload: dict) -> None:
            async with send_lock:
                try:
                    await websocket.send_json(payload)
                except (WebSocketDisconnect, WebSocketDisconnected, RuntimeError):
                    pass

        async def send_bytes(data: bytes) -> None:
            async with send_lock:
                try:
                    await websocket.send_bytes(data)
                except (WebSocketDisconnect, WebSocketDisconnected, RuntimeError):
                    pass

        async def forward_voice(connection: VoiceConnection) -> None:
            try:
                async for event in connection.events():
                    await dispatch_voice_event(event)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - surface provider failures to UI
                await send_json({"type": "error", "v": 1, "error": str(exc)})

        async def dispatch_voice_event(event: VoiceEvent) -> None:
            if event.kind == "audio" and event.data:
                await send_bytes(event.data)
            elif event.kind == "transcript":
                await send_json(
                    {
                        "type": "transcript",
                        "v": 1,
                        "source": event.source,
                        "text": event.text,
                        "final": event.final,
                        "session_id": str(session_id) if session_id else None,
                    }
                )
            elif event.kind == "interrupted":
                await send_json({"type": "interrupted", "v": 1})
            elif event.kind == "status":
                await send_json({"type": "voice.status", "v": 1, "status": event.detail})
            elif event.kind == "error":
                await send_json({"type": "error", "v": 1, "error": event.detail})

        async def ensure_voice() -> bool:
            nonlocal voice_connection, voice_task, voice_failed
            if voice_connection is not None:
                return True
            if voice_failed:
                return False
            if not voice_provider.configured:
                voice_failed = True
                await send_json(
                    {
                        "type": "error",
                        "v": 1,
                        "error": "Voice provider is not configured.",
                    }
                )
                return False
            try:
                voice_connection = await voice_provider.open(brain.system_prompt)
                voice_task = asyncio.create_task(forward_voice(voice_connection))
                await send_json(
                    {
                        "type": "session.started",
                        "v": 1,
                        "session_id": str(session_id) if session_id else None,
                        "voice_provider": voice_provider.name,
                    }
                )
                return True
            except Exception as exc:  # noqa: BLE001 - surface provider failures to UI
                voice_failed = True
                voice_connection = None
                await send_json({"type": "error", "v": 1, "error": str(exc)})
                return False

        async def close_voice() -> None:
            nonlocal voice_connection, voice_task, voice_failed
            if voice_task is not None:
                voice_task.cancel()
                try:
                    await voice_task
                except asyncio.CancelledError:
                    pass
                voice_task = None
            if voice_connection is not None:
                await voice_connection.close()
                voice_connection = None
            voice_failed = False

        await send_json(
            {
                "type": "ready",
                "v": 1,
                "name": "Lisa",
                "provider": brain.provider_name,
                "voice_provider": voice_provider.name,
            }
        )

        try:
            while True:
                message = await websocket.receive()

                if message.get("bytes") is not None:
                    pcm = message["bytes"]
                    if muted:
                        continue
                    if await ensure_voice():
                        assert voice_connection is not None
                        await voice_connection.send_audio(pcm)
                    continue

                text = message.get("text")
                if text is None:
                    continue

                if text == "ping":
                    await send_json({"type": "pong", "v": 1})
                    continue

                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    await send_json({"type": "echo", "v": 1, "text": text})
                    continue

                if not isinstance(payload, dict):
                    await send_json({"type": "echo", "v": 1, "text": text})
                    continue

                message_type = payload.get("type")

                if message_type == "session.start":
                    raw_id = payload.get("session_id")
                    if raw_id:
                        try:
                            session_id = uuid.UUID(str(raw_id))
                        except ValueError:
                            await send_json(
                                {"type": "error", "v": 1, "error": "Invalid session id"}
                            )
                            continue
                    await ensure_voice()
                    continue

                if message_type == "mic.state":
                    muted = bool(payload.get("muted", False))
                    if voice_connection is not None:
                        await voice_connection.set_muted(muted)
                    await send_json({"type": "mic.state", "v": 1, "muted": muted})
                    continue

                if message_type in {"interruption", "barge_in"}:
                    if voice_connection is not None:
                        await voice_connection.interrupt()
                    else:
                        await send_json({"type": "interrupted", "v": 1})
                    continue

                if message_type == "session.stop":
                    await close_voice()
                    await send_json({"type": "session.stopped", "v": 1})
                    continue

                if message_type != "chat":
                    await send_json({"type": "echo", "v": 1, "text": text})
                    continue

                try:
                    request = ChatRequest.model_validate(payload)
                except ValueError as exc:
                    await send_json({"type": "error", "v": 1, "error": str(exc)})
                    continue

                chat_session = await brain.sessions.get_or_create(request.session_id)
                await send_json(
                    {
                        "type": "assistant_start",
                        "v": 1,
                        "session_id": str(chat_session.id),
                    }
                )
                try:
                    async for chunk in brain.respond_stream(chat_session, request.text):
                        await send_json(
                            {
                                "type": "assistant_delta",
                                "v": 1,
                                "session_id": str(chat_session.id),
                                "text": chunk,
                            }
                        )
                except Exception as exc:  # noqa: BLE001 - surface provider errors to UI
                    await send_json({"type": "error", "v": 1, "error": str(exc)})
                    continue

                await send_json(
                    {
                        "type": "assistant_done",
                        "v": 1,
                        "session_id": str(chat_session.id),
                    }
                )
        except (WebSocketDisconnect, WebSocketDisconnected):
            return
        finally:
            await close_voice()

    return app


app = create_app()
