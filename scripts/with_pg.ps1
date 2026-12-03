param(
    [Parameter(Mandatory=$true)]
    [string]$Command
)

$ErrorActionPreference = "Stop"
$PgBin = "C:\Program Files\PostgreSQL\18\bin"
$DataDir = "C:\Users\AmithKrishnan(G1)XIN\.gemini\antigravity\scratch\pgdata_demo"
$LogFile = "C:\Users\AmithKrishnan(G1)XIN\.gemini\antigravity\scratch\pgdata_demo.log"
$Port = 55432

if (-not (Test-Path $DataDir)) {
    & "$PgBin\initdb.exe" -D $DataDir -U postgres -A trust --encoding=UTF8 --locale=C | Out-Null
}

& "$PgBin\pg_ctl.exe" -D $DataDir -l $LogFile -o "-p $Port" start | Out-Null
try {
    $exists = & "$PgBin\psql.exe" -h 127.0.0.1 -p $Port -U postgres -tAc "SELECT 1 FROM pg_database WHERE datname='store_ops_poc_demo'"
    if ($exists -ne "1") {
        & "$PgBin\createdb.exe" -h 127.0.0.1 -p $Port -U postgres store_ops_poc_demo
    }
    $env:PGHOST = "127.0.0.1"
    $env:PGPORT = "$Port"
    $env:PGDATABASE = "store_ops_poc_demo"
    $env:PGUSER = "postgres"
    $env:PGPASSWORD = "demo_local_only"
    Invoke-Expression $Command
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    & "$PgBin\pg_ctl.exe" -D $DataDir stop -m fast | Out-Null
}
