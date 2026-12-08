# Stop uvicorn / anything listening on the API port (default 8000).
param(
    [int]$Port = 8000
)

$stopped = @()

Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*uvicorn*" -and $_.CommandLine -like "*--port $Port*" } |
    ForEach-Object {
        Write-Host "Stopping uvicorn PID $($_.ProcessId)" -ForegroundColor Yellow
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        $stopped += $_.ProcessId
    }

Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object {
        $listenerPid = $_.OwningProcess
        if ($listenerPid -notin $stopped) {
            $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$listenerPid" -ErrorAction SilentlyContinue
            $cmd = $proc.CommandLine
            Write-Host "Stopping listener on :$Port PID $listenerPid $(if ($cmd) { $cmd } else { '(no command line)' })" -ForegroundColor Yellow
            Stop-Process -Id $listenerPid -Force -ErrorAction SilentlyContinue
            $null = & taskkill.exe /F /PID $listenerPid 2>&1
            $stopped += $listenerPid
        }
    }

Start-Sleep -Milliseconds 800

$still = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
if ($still) {
    foreach ($listenerPid in $still) {
        $null = & taskkill.exe /F /PID $listenerPid 2>&1
    }
    Start-Sleep -Milliseconds 500
}
$still = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($still) {
    $pids = ($still | Select-Object -ExpandProperty OwningProcess -Unique) -join ", "
    Write-Host "ERROR: Port $Port still in use (PID $pids)." -ForegroundColor Red
    Write-Host "Run in an elevated PowerShell: taskkill /F /PID $pids" -ForegroundColor Yellow
    exit 1
}

Write-Host "Port $Port is free." -ForegroundColor Green
exit 0