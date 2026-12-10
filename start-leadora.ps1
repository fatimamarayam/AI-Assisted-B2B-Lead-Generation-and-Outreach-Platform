# Start Leadora on a Windows PC without Docker: Ollama, backend (port 8000) and frontend (port 5173).
# Run from the repo folder:   powershell -ExecutionPolicy Bypass -File .\start-leadora.ps1
# Each server opens in its own window; close a window (or press Ctrl+C in it) to stop that server.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Test-Port($port) { [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

# 1. Ollama (the AI model runner)
$ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
if (Test-Port 11434) { Write-Host "Ollama is already running." }
elseif (Test-Path $ollama) { Write-Host "Starting Ollama..."; Start-Process $ollama; Start-Sleep 5 }
else { Write-Warning "Ollama is not installed. Research and email drafting will fail until it is (see README)." }

# 2. Backend
if (Test-Port 8000) { Write-Host "Backend is already running on port 8000." }
else {
    $be = Join-Path $root "backend"
    if (-not (Test-Path (Join-Path $be ".venv\Scripts\python.exe"))) { throw "backend\.venv is missing. Follow 'Run without Docker' in README.md first." }
    if (-not (Test-Path (Join-Path $be ".env"))) { throw "backend\.env is missing. Create it as described in README.md." }
    Write-Host "Starting backend on http://localhost:8000 ..."
    Start-Process powershell -WorkingDirectory $be -ArgumentList '-NoExit', '-Command',
        '$host.UI.RawUI.WindowTitle = ''Leadora backend''; .\.venv\Scripts\alembic.exe upgrade head; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000'
}

# 3. Frontend
if (Test-Port 5173) { Write-Host "Frontend is already running on port 5173." }
else {
    $fe = Join-Path $root "frontend"
    if (-not (Test-Path (Join-Path $fe "node_modules"))) { throw "frontend\node_modules is missing. Run 'npm install' in the frontend folder first." }
    Write-Host "Starting frontend on http://localhost:5173 ..."
    Start-Process powershell -WorkingDirectory $fe -ArgumentList '-NoExit', '-Command',
        '$host.UI.RawUI.WindowTitle = ''Leadora frontend''; npm run dev -- --port 5173 --strictPort'
}

# 4. Wait until both answer, then open the app
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline -and -not ((Test-Port 8000) -and (Test-Port 5173))) { Start-Sleep 1 }
if ((Test-Port 8000) -and (Test-Port 5173)) {
    Write-Host "Leadora is running. Opening http://localhost:5173 ..." -ForegroundColor Green
    Start-Process "http://localhost:5173"
} else { Write-Warning "A server did not start within 60 s. Check the 'Leadora backend' and 'Leadora frontend' windows for errors." }
