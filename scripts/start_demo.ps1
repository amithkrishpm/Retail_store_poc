# One-time / pre-demo setup: reset DB, start API, print the exact URLs to open.
# Frontend: run separately in another terminal (see below).

Set-Location $PSScriptRoot\..
$repoRoot = (Get-Location).Path
$env:PYTHONPATH = $repoRoot

$Port = 8000
if ($env:VITE_DEV_API_PORT) { $Port = [int]$env:VITE_DEV_API_PORT }

Write-Host "`n=== G10X Store Operations — demo startup ===`n" -ForegroundColor Cyan

Write-Host "[1/3] Resetting demo database..." -ForegroundColor Yellow
python -m src.reset_demo --confirm-demo
if (-not $?) {
    Write-Host "Reset failed. Check PostgreSQL on 5432 and .env (PGPORT, passwords)." -ForegroundColor Red
    exit 1
}

Write-Host "`n[2/3] Starting backend on port $Port..." -ForegroundColor Yellow
Write-Host "      (This script starts the API in the foreground. Open a NEW terminal for the frontend.)`n" -ForegroundColor DarkGray

$presenterUrl = "http://localhost:5173/login?quick=1&next=/lead/console"
$dashboardUrl = "http://localhost:5173/login?quick=1&next=/lead/dashboard"

Write-Host "When Vite is running, open:" -ForegroundColor Green
Write-Host "  Presenter (hidden tab):  $presenterUrl" -ForegroundColor White
Write-Host "  Main demo (Sarah):       $dashboardUrl" -ForegroundColor White
Write-Host "`n  Password for all accounts: g10x-demo-only" -ForegroundColor DarkGray
Write-Host "  Presenter accounts: Sarah Mitchell or James Rodriguez only." -ForegroundColor DarkGray
Write-Host "  Shortcut (lead UI):      Ctrl+Shift+D opens presenter console`n" -ForegroundColor DarkGray

Write-Host "[3/3] In another terminal:" -ForegroundColor Yellow
Write-Host "  cd frontend" -ForegroundColor White
Write-Host "  # Ensure frontend/.env.local contains: VITE_API_MOCK=false" -ForegroundColor White
if ($Port -ne 8000) {
    Write-Host "  # And: VITE_DEV_API_PORT=$Port" -ForegroundColor White
}
Write-Host "  npm run dev`n" -ForegroundColor White

& $PSScriptRoot\run_backend.ps1 -Port $Port