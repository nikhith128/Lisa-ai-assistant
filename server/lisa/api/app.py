from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from lisa.settings import settings

app = FastAPI(title=settings.app_name, version="0.1.0")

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
        "provider": settings.provider,
    }


@app.websocket("/ws/session")
async def ws_session(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token")
    # Basic dev guard; Phase 10/Electron will harden auth/origin checks.
    if token != settings.session_token:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    await websocket.send_json({"type": "ready", "v": 1, "name": "Lisa"})
    try:
        while True:
            message = await websocket.receive()
            if "text" in message and message["text"] is not None:
                text = message["text"]
                if text == "ping":
                    await websocket.send_json({"type": "pong", "v": 1})
                else:
                    await websocket.send_json({"type": "echo", "v": 1, "text": text})
            elif "bytes" in message and message["bytes"] is not None:
                # Phase 3 will handle PCM audio frames.
                await websocket.send_json({"type": "ack", "v": 1, "bytes": len(message["bytes"])})
    except WebSocketDisconnect:
        return
