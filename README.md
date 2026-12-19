# Lisa

Lisa is a Windows desktop AI companion (in development). This repository currently contains the Phase 3 foundation: Vite/React frontend, FastAPI backend with Gemini text chat and live voice, docs, and reference images.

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
