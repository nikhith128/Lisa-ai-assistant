# Lisa

Lisa is a Windows desktop AI companion (in development). The repository now includes the Phase 4 character-asset pipeline: Vite/React frontend, FastAPI backend with Gemini text chat and live voice, VRM validation tooling, docs, and reference images.

## Run (Phase 3)

### Backend

```powershell
cd server
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy ..\.env.example ..\.env
```

Set `GEMINI_API_KEY` in `..\.env`, then:

```powershell
python main.py
```

No API key? Set `LISA_PROVIDER=echo` and `LISA_VOICE_PROVIDER=echo` in `..\.env` for local UI development.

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

