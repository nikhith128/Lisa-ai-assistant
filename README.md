# Lisa

Lisa is a Windows desktop AI companion featuring a Vite/React + Three.js/VRM 3D avatar frontend, FastAPI backend with Gemini text chat and live voice, local long-term memory + persistent sessions, default-deny computer automation tools with approvals and audit logging, opt-in on-device visual awareness, and a secure Electron desktop shell (`desktop/`).

## Run (Browser Dev Mode)

Quick start (starts both backend and frontend in separate PowerShell windows using the root `.venv`):

```powershell
.\scripts\dev.ps1
```

### Backend

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./server[dev]"
copy .env.example .env
```

Set `GEMINI_API_KEY` in `.env`, then:

```powershell
cd server
python main.py
```

No API key? Set `LISA_PROVIDER=echo` and `LISA_VOICE_PROVIDER=echo` in `.env` for local UI development.

### Frontend

```powershell
cd web
npm install
npm run dev
```

Frontend: `http://localhost:5173`  
Backend health: `http://127.0.0.1:8000/health`  
Chat API: `POST http://127.0.0.1:8000/api/chat`  
WebSocket: `ws://127.0.0.1:8000/ws/session?token=change-me-dev-token`

## Character asset pipeline (Phase 4)

Build the Lisa VRM from `docs/CHARACTER_SPEC.md`. Track provenance in `docs/ASSETS.md`.

The final export must be placed at:

```text
assets/character/lisa/export/lisa_halfbody.vrm
```

Validate it with:

```powershell
scripts/validate_vrm.ps1 -Path assets/character/lisa/export/lisa_halfbody.vrm
```

## Electron Desktop Shell

See [desktop/README.md](desktop/README.md) to run or package the Windows desktop app (`cd desktop; npm install; npm run dev`).

## Additional APIs
- Memory: `GET/POST /api/memories`, `PATCH/DELETE /api/memories/{id}`, `POST /api/memories/forget`, `GET /api/memories/export`
- Sessions: `GET /api/sessions`, `GET /api/sessions/{session_id}/transcript`
- Tools & Audit: `GET /api/tools`, `POST /api/tools/execute`, `GET /api/tools/approvals`, `POST /api/tools/approvals/{id}/approve|reject`, `POST /api/tools/stop`, `GET /api/audit`

