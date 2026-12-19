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
) -> FastAPI:
    config = config or default_settings
    if brain is None:
        persona = load_persona(config.persona_path)
        brain = BrainService(
            provider=build_text_provider(config),
            system_prompt=persona.system_prompt,
            sessions=SessionStore(),
        )

    app = FastAPI(title=config.app_name, version="0.2.0")
    app.state.brain = brain
    app.state.config = config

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
        await websocket.send_json(
            {
                "type": "ready",
                "v": 1,
                "name": "Lisa",
                "provider": brain.provider_name,
            }
        )
        try:
            while True:
                message = await websocket.receive()
                if message.get("bytes") is not None:
                    # Phase 3 will handle PCM audio frames.
                    await websocket.send_json(
                        {"type": "ack", "v": 1, "bytes": len(message["bytes"])}
                    )
                    continue

                text = message.get("text")
                if text is None:
                    continue

                if text == "ping":
                    await websocket.send_json({"type": "pong", "v": 1})
                    continue

                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "echo", "v": 1, "text": text})
                    continue

                if not isinstance(payload, dict) or payload.get("type") != "chat":
                    await websocket.send_json({"type": "echo", "v": 1, "text": text})
                    continue

                try:
                    request = ChatRequest.model_validate(payload)
                except ValueError as exc:
                    await websocket.send_json({"type": "error", "v": 1, "error": str(exc)})
                    continue

                session = await brain.sessions.get_or_create(request.session_id)
                await websocket.send_json(
                    {
                        "type": "assistant_start",
                        "v": 1,
                        "session_id": str(session.id),
                    }
                )
                try:
                    async for chunk in brain.respond_stream(session, request.text):
                        await websocket.send_json(
                            {
                                "type": "assistant_delta",
                                "v": 1,
                                "session_id": str(session.id),
                                "text": chunk,
                            }
                        )
                except Exception as exc:  # noqa: BLE001 - surface provider errors to UI
                    await websocket.send_json(
                        {"type": "error", "v": 1, "error": str(exc)}
                    )
                    continue

                await websocket.send_json(
                    {
                        "type": "assistant_done",
                        "v": 1,
                        "session_id": str(session.id),
                    }
                )
        except (WebSocketDisconnect, WebSocketDisconnected):
            return

    return app


app = create_app()
