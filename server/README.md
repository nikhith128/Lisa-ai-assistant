# Lisa Backend (Phase 2 AI brain)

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

For API-free development, set `LISA_PROVIDER=echo`.

## Endpoints

- `GET /health`
- `POST /api/chat` with `{"text": "hello", "session_id": null}`
- `GET /api/sessions/{session_id}/transcript`
- `WS /ws/session?token=change-me-dev-token`

WebSocket chat message:

```json
{"type": "chat", "text": "hello", "session_id": null}
```
