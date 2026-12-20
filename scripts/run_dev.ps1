#Requires -Version 5.1
<#
.SYNOPSIS
Starts the SkinWise backend and frontend in two PowerShell windows.

.DESCRIPTION
Uses the repository's .venv (Python 3.11) and paths relative to this script, so
it works from any current directory. The backend listens on port 8000 and the
static frontend on http://localhost:5173.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\scripts\run_dev.ps1
#>

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$frontendDir = Join-Path $repoRoot "frontend"
$venvActivate = Join-Path $repoRoot ".venv\Scripts\Activate.ps1"
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $venvActivate) -or -not (Test-Path $python)) {
    Write-Error "Virtual environment not found at $repoRoot\.venv. Create it with Python 3.11 first."
    exit 1
}

$backendCommand = "& '$venvActivate'; Set-Location '$repoRoot'; & '$python' -m uvicorn backend.app.main:app --reload --port 8000"
$frontendCommand = "& '$venvActivate'; Set-Location '$frontendDir'; & '$python' -m http.server 5173"

Start-Process -FilePath "powershell.exe" -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $backendCommand
)
Start-Process -FilePath "powershell.exe" -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $frontendCommand
)

Write-Host "Backend started in a new window: http://localhost:8000"
Write-Host "Frontend started in a new window: http://localhost:5173"
Write-Host "If the database is new or stale, run: .\.venv\Scripts\python.exe -m alembic upgrade head"
Write-Host "Check .env has CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173 and COOKIE_SECURE=false for local HTTP."
