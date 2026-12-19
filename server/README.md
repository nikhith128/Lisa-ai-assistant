# Lisa Backend (Phase 1 foundation)

## Setup (Windows)

```powershell
cd server
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy ..\.env.example ..\.env
python main.py
```

Health check: `http://127.0.0.1:8000/health`  
WebSocket: `ws://127.0.0.1:8000/ws/session?token=change-me-dev-token`
