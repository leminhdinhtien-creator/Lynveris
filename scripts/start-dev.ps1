param([int]$Port = 8000, [switch]$Migrate, [switch]$Deep)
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
if ($Deep) {
    $env:LYNVERIS_DEEP_INSPECTION_ENABLED = 'true'
    $env:LYNVERIS_REDIRECT_TRACE_ENABLED = 'true'
    $env:LYNVERIS_SERVER_FEEDS_DEFAULT = 'true'
    $env:LYNVERIS_DOMAIN_FEEDS_ENABLED = 'true'
    $savedFeed = & $pythonExe -c "from lynveris.config import Settings; print(Settings().phishtank_snapshot_path or '')"
    if (-not $savedFeed) {
        $env:LYNVERIS_PHISHTANK_SNAPSHOT_PATH = Join-Path $projectRoot '.verification/feeds/phishtank.csv'
        $env:LYNVERIS_PHISHTANK_AUTO_REFRESH = 'true'
    }
    if (-not $env:LYNVERIS_PREVIEW_BROWSER) {
        $localChrome = Join-Path $env:ProgramFiles 'Google/Chrome/Application/chrome.exe'
        if (Test-Path -LiteralPath $localChrome) { $env:LYNVERIS_PREVIEW_BROWSER = $localChrome }
    }
    & $pythonExe -c "import dns, PIL, playwright"
    if ($LASTEXITCODE -ne 0) { throw 'Install preview dependencies with .venv/scripts/python -m pip install -e ./backend[preview]' }
}
& $pythonExe -m uvicorn lynveris.api:app --host 127.0.0.1 --port $Port --no-access-log --no-proxy-headers
