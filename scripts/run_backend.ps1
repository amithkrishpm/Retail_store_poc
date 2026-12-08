# Run the FastAPI backend (from repo root).
param(
    # Use 8010 if an old zombie process is stuck on 8000: then set VITE_DEV_API_PORT=8010 in frontend/.env.local
    [int]$Port = 8000
)

Set-Location $PSScriptRoot\..
$repoRoot = (Get-Location).Path
$env:PYTHONPATH = $repoRoot
$mainPy = Join-Path $repoRoot "backend\app\main.py"
if (-not (Test-Path $mainPy)) {
    Write-Host "ERROR: Run scripts\run_backend.ps1 from the store-operations-data repo (missing $mainPy)" -ForegroundColor Red
    exit 1
}
if (-not $env:PGUSER) { $env:PGUSER = "store_app" }
# API pool uses store_app; UI demo reset uses get_admin_conn (postgres). Keep postgres password in .env as PGPASSWORD or PGADMIN_PASSWORD.
if (-not $env:STORE_APP_PASSWORD) { $env:STORE_APP_PASSWORD = $env:PGPASSWORD }
# Optional: tell lumix/service.py where lumi-core 0.1.0 is installed (do not put the whole venv on PYTHONPATH).
if (-not $env:LUMI_CORE_SITE_PACKAGES) {
    $userHome = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
    $candidate = Join-Path $userHome "ai-supply-chain-assistant\venv\Lib\site-packages"
    if (Test-Path (Join-Path $candidate "lumi\runtime\executor.py")) {
        $env:LUMI_CORE_SITE_PACKAGES = (Resolve-Path $candidate).Path
    }
}
& $PSScriptRoot\stop_backend.ps1 -Port $Port
$stopExit = if ($null -ne $LASTEXITCODE) { $LASTEXITCODE } else { 0 }
if ($stopExit -ne 0) {
    Write-Host "stop_backend failed (exit $stopExit)." -ForegroundColor Red
    exit $stopExit
}

Write-Host "Repo: $repoRoot" -ForegroundColor DarkGray
Write-Host "API: http://127.0.0.1:${Port}/ready  (must include api_features: assistant_chat)" -ForegroundColor DarkCyan
if ($Port -ne 8000) {
    Write-Host "Set VITE_DEV_API_PORT=$Port in frontend/.env.local and restart Vite." -ForegroundColor Yellow
}
python -c "import backend.app.api.v1.router as r; assert 'assistant/chat' in open(r.__file__, encoding='utf-8').read(), 'router missing chat'; print('Router OK:', r.__file__)"
if (-not $?) {
    Write-Host "Router preflight failed — fix backend/app/api/v1/router.py before starting uvicorn." -ForegroundColor Red
    exit 1
}
# No --reload on first line: stale reload watchers caused port 8000 to keep serving old routes.
# For live reload after chat works, add:  --reload --reload-dir backend
Write-Host "LumiX: BEDROCK_ROLE_ARN + aws configure; terminal logs [LumiX] answer=MODEL|FALLBACK per chat." -ForegroundColor DarkGray
python -c "from backend.app.config import get_settings; from backend.app.lumix import bedrock; s=get_settings(); import sys; exit(0 if (s.lumix_mode!='real' or bedrock.llm_available()) else 1)" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "WARN: LUMIX_MODE=real but Bedrock is off (missing boto3/litellm or aws configure). Run: pip install boto3 litellm" -ForegroundColor Yellow
}
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port $Port --log-level info