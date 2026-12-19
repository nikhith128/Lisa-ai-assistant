# Lisa Backend (Phase 3 voice engine)

## Setup (Windows)

```powershell
cd server
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy ..\.env.example ..\.env
```

Set `GEMINI_API_KEY` in `..\.env`, then run:

```powershell
python main.py
```

For API-free development, set:

```env
LISA_PROVIDER=echo
LISA_VOICE_PROVIDER=echo
```

## Endpoints

- `GET /health`
- `POST /api/chat` with `{"text": "hello", "session_id": null}`
- `GET /api/sessions/{session_id}/transcript`
- `WS /ws/session?token=change-me-dev-token`

WebSocket text events (Phase 3):

```json
{"type": "session.start", "v": 1}
{"type": "mic.state", "v": 1, "muted": false}
{"type": "interruption", "v": 1}
{"type": "session.stop", "v": 1}
```

Binary frames are 16 kHz mono PCM16 mic audio. Assistant audio is returned as binary 24 kHz mono PCM16. JSON events include `ready`, `session.started`, `transcript`, `interrupted`, `voice.status`, and `error`.
