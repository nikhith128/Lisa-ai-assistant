$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

# Start backend in a separate PowerShell window
Start-Process powershell -ArgumentList @(
  '-NoExit',
  '-Command',
  "cd '$root\server'; & '$root\.venv\Scripts\Activate.ps1'; python main.py"
)

# Start frontend in a separate PowerShell window
Start-Process powershell -ArgumentList @(
  '-NoExit',
  '-Command',
  "cd '$root\web'; npm run dev"
)
