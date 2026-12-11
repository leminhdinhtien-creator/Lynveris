param([int]$Port = 8000, [switch]$Migrate)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) {
    python -m venv .venv
    & $pythonExe -m pip install -r backend/requirements.lock
    & $pythonExe -m pip install --no-deps -e backend
}
if ($Migrate) {
    # Use a migration account explicitly. The local runtime role cannot alter schema.
    & $pythonExe -m alembic -c backend/alembic.ini upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed. Use the migration account, not the runtime role.' }
}
Write-Host "Lynveris 2.0 API: http://127.0.0.1:$Port" -ForegroundColor Cyan
Write-Host "Web Admin Kiem Duyet & Sandbox: http://127.0.0.1:$Port/admin (cấu hình LYNVERIS_ADMIN_PASSCODE trong .env)" -ForegroundColor Green
& $pythonExe -X utf8 -m uvicorn lynveris.api:app --host 127.0.0.1 --port $Port --no-access-log --no-proxy-headers
