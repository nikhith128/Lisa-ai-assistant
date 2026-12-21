# Lisa Desktop (Electron Shell — Phase 10)

Secure Windows desktop shell wrapping the built `web/` renderer and local `server/` FastAPI backend.

## Security Defaults
- `contextIsolation: true`
- `nodeIntegration: false`
- `sandbox: true`
- Restricted `preload.cjs` IPC allowlist (`window.lisaDesktop`)
- Trusted-origin navigation guard and media-only permission handler

## Shortcuts
- `Ctrl+Shift+L` — Show / hide Lisa
- `Ctrl+Shift+M` — Toggle compact floating always-on-top mode

## Run in Dev Mode
```powershell
cd desktop
npm install
npm run dev
```

Make sure `web/` is running on `http://127.0.0.1:5173` (Electron reuses an already-running backend on `127.0.0.1:8000` or launches `server/main.py` automatically).

## Package Windows Installer
```powershell
cd ..\web
npm run build
cd ..\desktop
npm run dist
```
