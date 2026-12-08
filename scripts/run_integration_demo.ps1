# Full-stack demo: verify DB, backend, frontend (real API).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$env:PYTHONPATH = (Get-Location).Path
Write-Host "== DB verify =="
python scripts/verify_db.py
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Database not reachable. As Administrator:"
    Write-Host "  Restart-Service postgresql-x64-18"
    Write-Host "Or stop uvicorn/python processes still holding connections, then re-run verify_db.py"
    exit 1
}

Write-Host "== LumiX deps =="
python scripts/install_lumi_core.py

Write-Host "== Backend (new window) =="
Write-Host "  .\scripts\run_backend.ps1"
Write-Host "== Frontend =="
Write-Host "  cd frontend; npm run dev  (uses .env.local VITE_API_MOCK=false)"
Write-Host "== Walkthrough =="
Write-Host "  cd frontend; `$env:BASE_URL='http://localhost:5173'; node scripts/walkthrough.mjs"