# Confirm the backend exposes LumiX chat (not a zombie process on :8000).
param([int]$Port = 8000)

$url = "http://127.0.0.1:${Port}/ready"
try {
    $j = (Invoke-WebRequest $url -UseBasicParsing).Content | ConvertFrom-Json
} catch {
    Write-Host "FAIL: No response from $url — is the backend running?" -ForegroundColor Red
    exit 1
}
if ($j.api_features -contains "assistant_chat") {
    Write-Host "OK: LumiX chat API on port $Port" -ForegroundColor Green
    if ($j.router_module) { Write-Host "Router: $($j.router_module)" }
    exit 0
}
Write-Host "FAIL: $url returned old backend (no api_features). Zombie process on port $Port?" -ForegroundColor Red
Write-Host "Run: .\scripts\stop_backend.ps1 -Port $Port; .\scripts\run_backend.ps1 -Port $Port" -ForegroundColor Yellow
Write-Host "Or use port 8010: .\scripts\run_backend.ps1 -Port 8010  + VITE_DEV_API_PORT=8010 in frontend/.env.local" -ForegroundColor Yellow
exit 1