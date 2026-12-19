param(
  [Parameter(Mandatory = $true)]
  [string]$Path
)

$repoRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
  $python = "python"
}

Push-Location (Join-Path $repoRoot "server")
try {
  & $python -m lisa.assets.vrm $Path
  exit $LASTEXITCODE
}
finally {
  Pop-Location
}
