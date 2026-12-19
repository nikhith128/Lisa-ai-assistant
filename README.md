# Lisa

Lisa is a Windows desktop AI companion (in development). This repository currently contains the Phase 1 foundation: Vite/React frontend, FastAPI backend, docs, and reference images.

## Run (Phase 1)

### Backend

```powershell
cd server
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy ..\.env.example ..\.env
python main.py
```

### Frontend

```powershell
cd web
npm install
npm run dev
```

Frontend: `http://localhost:5173`  
Backend health: `http://127.0.0.1:8000/health`
