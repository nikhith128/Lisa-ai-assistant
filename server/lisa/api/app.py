import asyncio
import json
import logging
import struct
import time
import uuid
from pathlib import Path

logger = logging.getLogger("uvicorn.error")

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.websockets import WebSocketDisconnected

from lisa.audit import AuditLog
from lisa.brain import BrainService, load_persona
from lisa.brain.service import VisualCue
from lisa.memory import MemoryStore, PersistentSessionStore
from lisa.providers.base import ProviderConfigurationError
from lisa.providers.factory import build_text_provider
from lisa.settings import Settings
from lisa.settings import settings as default_settings
from lisa.tools import ToolPolicyError, ToolRegistry, load_tool_policy, register_builtin_tools
from lisa.tools.policy import detect_confirmation, has_browser_intent
from lisa.voice import VoiceConnection, VoiceEvent, build_voice_provider


class VisualCuePayload(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    confidence: float = Field(0.0, ge=0.0, le=1.0)


class ChatRequest(BaseModel):
    session_id: uuid.UUID | None = None
    text: str = Field(min_length=1, max_length=8000)
    visual_cue: VisualCuePayload | None = None


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    reply: str
    provider: str
    memories_used: list[dict] = Field(default_factory=list)
    tool_events: list[dict] = Field(default_factory=list)


class MemoryCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=1000)
    category: str = Field("note", max_length=60)


class MemoryUpdateRequest(BaseModel):
    content: str | None = Field(None, min_length=1, max_length=1000)
    category: str | None = Field(None, max_length=60)


class MemoryForgetRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)


class ToolExecuteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    args: dict = Field(default_factory=dict)


def create_app(
    *,
    config: Settings | None = None,
    brain: BrainService | None = None,
    voice_provider=None,
    memory_store: MemoryStore | None = None,
    audit_log: AuditLog | None = None,
    tool_registry: ToolRegistry | None = None,
) -> FastAPI:
    config = config or default_settings
    if memory_store is None:
        memory_store = MemoryStore(config.resolved_memory_db_path)
    if audit_log is None:
        audit_log = AuditLog(config.resolved_memory_db_path)
    if tool_registry is None:
        policy = load_tool_policy(config.tools_config_path)
        tool_registry = ToolRegistry(
            policy=policy,
            base_root=Path(config.workspace_root),
            audit_log=audit_log,
        )
        register_builtin_tools(tool_registry)
    if brain is None:
        persona = load_persona(config.persona_path)
        brain = BrainService(
            provider=build_text_provider(config),
            system_prompt=persona.system_prompt,
            sessions=PersistentSessionStore(memory_store, provider=config.provider),
            memory_store=memory_store,
        )
    if voice_provider is None:
        voice_provider = build_voice_provider(config)

    app = FastAPI(title=config.app_name, version="1.0.0")
    app.state.brain = brain
    app.state.config = config
    app.state.voice_provider = voice_provider
    app.state.memory_store = memory_store
    app.state.audit_log = audit_log
    app.state.tool_registry = tool_registry
    app.state.pending_browser = {}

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

    async def maybe_open_app_from_text(
        text: str,
        recent_launches: dict[str, float] | None = None,
        *,
        session_key: str = "default",
    ) -> dict | None:
        pending_map: dict[str, dict[str, str]] = app.state.pending_browser

        # First handle yes/no answer to a pending "open in browser?" prompt.
        if session_key in pending_map:
            answer = detect_confirmation(text)
            if answer == "yes":
                pending = pending_map.pop(session_key)
                url = pending["url"]
                label = pending["name"]
                try:
                    outcome = await tool_registry.execute("open_url", {"url": url})
                    return {
                        "type": "tool.event",
                        "v": 1,
                        "tool": "open_url",
                        "status": outcome.get("status"),
                        "args": {"name": label, "url": url},
                    }
                except (ToolPolicyError, ValueError, OSError) as exc:
                    return {
                        "type": "tool.event",
                        "v": 1,
                        "tool": "open_url",
                        "status": "denied",
                        "args": {"name": label, "url": url},
                        "error": str(exc),
                    }
            if answer == "no":
                pending = pending_map.pop(session_key)
                return {
                    "type": "tool.event",
                    "v": 1,
                    "tool": "open_url",
                    "status": "cancelled_browser",
                    "args": {"name": pending["name"], "url": pending["url"]},
                }
            # Unrelated message clears the old prompt.
            pending_map.pop(session_key, None)

        # Check YouTube play/search requests before plain 'open youtube'.
        yt_query = tool_registry.policy.detect_youtube_request(text)
        if yt_query:
            now = time.monotonic()
            dedupe_key = f"yt:{yt_query.lower()}"
            if recent_launches is not None:
                if now - recent_launches.get(dedupe_key, 0.0) < 5.0:
                    return None
                recent_launches[dedupe_key] = now
            try:
                outcome = await tool_registry.execute("play_youtube", {"query": yt_query})
                watch_url = (outcome.get("result") or {}).get("url") or yt_query
                return {
                    "type": "tool.event",
                    "v": 1,
                    "tool": "play_youtube",
                    "status": outcome.get("status"),
                    "args": {"name": f"YouTube: {yt_query}", "url": watch_url},
                }
            except (ToolPolicyError, ValueError, OSError) as exc:
                return {
                    "type": "tool.event",
                    "v": 1,
                    "tool": "play_youtube",
                    "status": "denied",
                    "args": {"name": yt_query},
                    "error": str(exc),
                }

        # Check allowlisted URL requests: if it's NOT a desktop app and the user didn't
        # explicitly mention Chrome/browser, ask first before opening in the browser.
        url_hit = tool_registry.policy.detect_open_url_request_with_label(text)
        if url_hit:
            label, url = url_hit
            # If a desktop app with that same name exists (unlikely for yt/ig), prefer desktop app.
            desktop_match = tool_registry.policy.resolve_app_key(label)
            if not desktop_match and not has_browser_intent(text):
                pending_map[session_key] = {"name": label, "url": url}
                return {
                    "type": "tool.event",
                    "v": 1,
                    "tool": "open_url",
                    "status": "ask_browser",
                    "args": {"name": label, "url": url},
                }
            if not desktop_match:
                now = time.monotonic()
                dedupe_key = f"url:{url}"
                if recent_launches is not None:
                    if now - recent_launches.get(dedupe_key, 0.0) < 5.0:
                        return None
                    recent_launches[dedupe_key] = now
                try:
                    outcome = await tool_registry.execute("open_url", {"url": url})
                    return {
                        "type": "tool.event",
                        "v": 1,
                        "tool": "open_url",
                        "status": outcome.get("status"),
                        "args": {"name": label, "url": url},
                    }
                except (ToolPolicyError, ValueError, OSError) as exc:
                    return {
                        "type": "tool.event",
                        "v": 1,
                        "tool": "open_url",
                        "status": "denied",
                        "args": {"name": label, "url": url},
                        "error": str(exc),
                    }

        app_key = tool_registry.policy.detect_open_app_request(text)
        if not app_key:
            return None
        now = time.monotonic()
        if recent_launches is not None:
            last = recent_launches.get(app_key, 0.0)
            if now - last < 5.0:
                return None
            recent_launches[app_key] = now
        try:
            outcome = await tool_registry.execute("open_app", {"name": app_key})
            return {
                "type": "tool.event",
                "v": 1,
                "tool": "open_app",
                "status": outcome.get("status"),
                "args": {"name": app_key},
            }
        except (ToolPolicyError, ValueError, OSError) as exc:
            return {
                "type": "tool.event",
                "v": 1,
                "tool": "open_app",
                "status": "denied",
                "args": {"name": app_key},
                "error": str(exc),
            }

    def tool_event_context(event: dict | None) -> str | None:
        if not event:
            return None
        tool_name = event.get("tool") or "open_app"
        args = event.get("args") or {}
        target = args.get("name") or args.get("url") or tool_name
        status = event.get("status")
        if status == "ask_browser":
            return (
                f"[Tool result: '{target}' is NOT installed as a desktop app, so it was NOT opened yet. "
                f"Tell the user it isn't a desktop app and ask: \"Can I open {target} in your browser?\"]"
            )
        if status == "cancelled_browser":
            return f"[Tool result: User chose NOT to open {target} in the browser.]"
        if status == "executed":
            return f"[Tool result: {tool_name}('{target}') SUCCEEDED and opened on Windows.]"
        if status == "pending_approval":
            return f"[Tool result: {tool_name}('{target}') is waiting for user approval in Tools & Audit.]"
        err = event.get("error") or "blocked by policy"
        return f"[Tool result: {tool_name}('{target}') FAILED: {err}.]"

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        session = await brain.sessions.get_or_create(request.session_id)
        cue = (
            VisualCue(label=request.visual_cue.label, confidence=request.visual_cue.confidence)
            if request.visual_cue is not None
            else None
        )
        tool_events: list[dict] = []
        app_event = await maybe_open_app_from_text(request.text, session_key=str(session.id))
        if app_event is not None:
            tool_events.append(app_event)
        used = []
        if brain.memory_store is not None:
            used = [m.to_dict() for m in await brain.memory_store.retrieve(request.text, limit=5)]
        try:
            reply = await brain.respond(
                session,
                request.text,
                visual_cue=cue,
                extra_context=tool_event_context(app_event),
            )
        except ProviderConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ChatResponse(
            session_id=session.id,
            reply=reply,
            provider=brain.provider_name,
            memories_used=used,
            tool_events=tool_events,
        )

    @app.get("/api/sessions")
    async def list_sessions() -> dict:
        sessions = await memory_store.list_sessions()
        return {"sessions": sessions}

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

    # ---- Phase 8: Memory API ----

    @app.get("/api/memories")
    async def list_memories(q: str | None = None, limit: int = 100) -> dict:
        items = await memory_store.list_memories(query=q, limit=limit)
        return {"memories": [item.to_dict() for item in items]}

    @app.post("/api/memories")
    async def create_memory(request: MemoryCreateRequest) -> dict:
        try:
            item, redacted = await memory_store.add_memory(
                content=request.content,
                category=request.category,
                source="user",
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"memory": item.to_dict(), "redacted": redacted}

    @app.patch("/api/memories/{memory_id}")
    async def update_memory(memory_id: str, request: MemoryUpdateRequest) -> dict:
        try:
            item = await memory_store.update_memory(
                memory_id=memory_id,
                content=request.content,
                category=request.category,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if item is None:
            raise HTTPException(status_code=404, detail="Memory not found.")
        return {"memory": item.to_dict()}

    @app.delete("/api/memories/{memory_id}")
    async def delete_memory(memory_id: str) -> dict:
        deleted = await memory_store.delete_memory(memory_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Memory not found.")
        return {"deleted": True, "id": memory_id}

    @app.post("/api/memories/forget")
    async def forget_memories(request: MemoryForgetRequest) -> dict:
        try:
            removed = await memory_store.forget_matching(request.query)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"removed": removed, "query": request.query}

    @app.get("/api/memories/export")
    async def export_memories() -> dict:
        return await memory_store.export_all()

    # ---- Phase 9: Tools, approvals & audit API ----

    @app.get("/api/tools")
    async def list_tools() -> dict:
        return {
            "default_policy": tool_registry.policy.default_policy,
            "workspace_root": str(
                tool_registry.policy.resolved_workspace(Path(config.workspace_root))
            ),
            "tools": tool_registry.list_tools(),
        }

    @app.post("/api/tools/execute")
    async def execute_tool(request: ToolExecuteRequest) -> dict:
        try:
            return await tool_registry.execute(request.name, request.args)
        except ToolPolicyError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/tools/approvals")
    async def list_approvals() -> dict:
        return {"approvals": await tool_registry.list_pending()}

    @app.post("/api/tools/approvals/{approval_id}/approve")
    async def approve_tool(approval_id: str) -> dict:
        try:
            return await tool_registry.approve(approval_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Approval request not found.") from exc
        except ToolPolicyError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/tools/approvals/{approval_id}/reject")
    async def reject_tool(approval_id: str) -> dict:
        rejected = await tool_registry.reject(approval_id)
        if not rejected:
            raise HTTPException(status_code=404, detail="Approval request not found.")
        return {"rejected": True, "id": approval_id}

    @app.post("/api/tools/stop")
    async def stop_tools() -> dict:
        cancelled = await tool_registry.stop_all()
        return {"stopped": True, "cancelled": cancelled}

    @app.get("/api/audit")
    async def get_audit(limit: int = 100) -> dict:
        return {"entries": await audit_log.list_recent(limit=limit)}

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
        audio_chunks_in = 0
        audio_bytes_in = 0
        audio_peak_in = 0
        recent_launches: dict[str, float] = {}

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
                logger.info(
                    "voice transcript source=%s final=%s text=%r",
                    event.source,
                    event.final,
                    event.text,
                )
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
                if event.source == "user" and event.final and event.text:
                    app_event = await maybe_open_app_from_text(
                        event.text,
                        recent_launches,
                        session_key=str(session_id) if session_id else "voice",
                    )
                    if app_event is not None:
                        await send_json(app_event)
            elif event.kind == "interrupted":
                logger.info("voice interrupted")
                await send_json({"type": "interrupted", "v": 1})
            elif event.kind == "status":
                logger.info("voice status=%s", event.detail)
                await send_json({"type": "voice.status", "v": 1, "status": event.detail})
            elif event.kind == "error":
                logger.error("voice error=%s", event.detail)
                await send_json({"type": "error", "v": 1, "error": event.detail})
            elif event.kind == "tool_call":
                await handle_voice_tool_call(event)

        async def handle_voice_tool_call(event: VoiceEvent) -> None:
            tool_name = event.tool_name or ""
            call_id = event.call_id or ""
            args = event.tool_args or {}

            if tool_name == "avatar_gesture":
                gesture = args.get("gesture")
                expression = args.get("expression")
                valid_gestures = {"nod", "shake", "wave", "shrug"}
                valid_expr = {"neutral", "happy", "sad", "relaxed", "surprised", "thinking"}
                payload: dict = {"type": "avatar.control", "v": 1}
                if gesture in valid_gestures:
                    payload["gesture"] = gesture
                if expression in valid_expr:
                    payload["expression"] = expression
                await send_json(payload)
                result = {"ok": True, "performed": payload}
                is_error = False
            elif tool_name in {"open_app", "open_url", "play_youtube"}:
                try:
                    if tool_name == "open_app":
                        resolved_key = tool_registry.policy.resolve_app_key(
                            str(args.get("name", ""))
                        )
                        if resolved_key:
                            now = time.monotonic()
                            if now - recent_launches.get(resolved_key, 0.0) < 5.0:
                                result = {"status": "executed", "name": resolved_key, "deduped": True}
                                is_error = False
                                if voice_connection is not None and call_id:
                                    await voice_connection.send_tool_result(
                                        call_id=call_id,
                                        name=tool_name,
                                        result=result,
                                        is_error=is_error,
                                    )
                                return
                            recent_launches[resolved_key] = now
                    outcome = await tool_registry.execute(tool_name, args)
                    result = outcome
                    is_error = False
                    await send_json(
                        {
                            "type": "tool.event",
                            "v": 1,
                            "tool": tool_name,
                            "status": outcome.get("status"),
                            "args": args,
                        }
                    )
                except (ToolPolicyError, ValueError, OSError) as exc:
                    result = {"ok": False, "error": str(exc)}
                    is_error = True
                    await send_json(
                        {
                            "type": "tool.event",
                            "v": 1,
                            "tool": tool_name,
                            "status": "denied",
                            "args": args,
                            "error": str(exc),
                        }
                    )
            else:
                result = {"ok": False, "error": f"Tool '{tool_name}' is not available in voice mode."}
                is_error = True

            if voice_connection is not None and call_id:
                try:
                    await voice_connection.send_tool_result(
                        call_id=call_id,
                        name=tool_name,
                        result=result,
                        is_error=is_error,
                    )
                except Exception:
                    logger.exception("voice send_tool_result failed")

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
                logger.info("voice session started provider=%s", voice_provider.name)
                await send_json(
                    {
                        "type": "session.started",
                        "v": 1,
                        "session_id": str(session_id) if session_id else None,
                        "voice_provider": voice_provider.name,
                    }
                )
                return True
            except Exception as exc:
                voice_failed = True
                voice_connection = None
                logger.exception("voice session open failed")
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
                    audio_chunks_in += 1
                    audio_bytes_in += len(pcm)
                    usable = len(pcm) - (len(pcm) % 2)
                    if usable >= 2:
                        samples = struct.unpack(f"<{usable // 2}h", pcm[:usable])
                        peak = max((abs(s) for s in samples), default=0)
                        audio_peak_in = max(audio_peak_in, peak)
                    if audio_chunks_in == 1 or audio_chunks_in % 20 == 0:
                        logger.info(
                            "voice mic in chunks=%d bytes=%d peak=%d/32768",
                            audio_chunks_in,
                            audio_bytes_in,
                            audio_peak_in,
                        )
                        audio_peak_in = 0
                    if await ensure_voice():
                        assert voice_connection is not None
                        try:
                            await voice_connection.send_audio(pcm)
                        except Exception as exc:
                            voice_failed = True
                            logger.exception("voice send_audio failed")
                            await send_json({"type": "error", "v": 1, "error": str(exc)})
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
                app_event = await maybe_open_app_from_text(
                    request.text,
                    recent_launches,
                    session_key=str(chat_session.id),
                )
                if app_event is not None:
                    await send_json(app_event)
                cue = (
                    VisualCue(
                        label=request.visual_cue.label,
                        confidence=request.visual_cue.confidence,
                    )
                    if request.visual_cue is not None
                    else None
                )
                memories_used = []
                if brain.memory_store is not None:
                    memories_used = [
                        m.to_dict()
                        for m in await brain.memory_store.retrieve(request.text, limit=5)
                    ]
                await send_json(
                    {
                        "type": "assistant_start",
                        "v": 1,
                        "session_id": str(chat_session.id),
                        "memories_used": memories_used,
                    }
                )
                try:
                    async for chunk in brain.respond_stream(
                        chat_session,
                        request.text,
                        visual_cue=cue,
                        extra_context=tool_event_context(app_event),
                    ):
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
