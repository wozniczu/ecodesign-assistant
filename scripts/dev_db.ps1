# Development database without Docker: a separate PostgreSQL instance on port 5434,
# stored in .pgdata. Uses the copy of PostgreSQL with pgvector made by build_pgvector.ps1
# and does not touch the instance that runs as a Windows service.
param([ValidateSet("start", "stop", "status")][string]$Action = "start")
$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
$data = Join-Path $root ".pgdata"
$bin = Join-Path $root ".pg\bin"
if (-not (Test-Path "$bin\initdb.exe")) { throw "Run scripts\build_pgvector.ps1 first" }

if ($Action -ne "start") {
    & "$bin\pg_ctl.exe" -D $data $Action
    exit $LASTEXITCODE
}

if (-not (Test-Path "$data\PG_VERSION")) {
    $pwfile = New-TemporaryFile
    try {
        [IO.File]::WriteAllText($pwfile.FullName, "ecodesign")
        & "$bin\initdb.exe" -D $data -U ecodesign --auth=scram-sha-256 `
            "--pwfile=$($pwfile.FullName)" --encoding=UTF8 --locale=C | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "initdb failed" }
    } finally { Remove-Item $pwfile.FullName }
    Add-Content "$data\postgresql.conf" "port = 5434`nlisten_addresses = 'localhost'" -Encoding ascii
}

& "$bin\pg_ctl.exe" -D $data status | Out-Null
if ($LASTEXITCODE -ne 0) {
    # Not piped: the server would inherit the pipe and the script would never return.
    $ctl = Start-Process "$bin\pg_ctl.exe" -PassThru -WindowStyle Hidden -ArgumentList `
        "-D `"$data`" -l `"$data\server.log`" -w start"
    $null = $ctl.Handle
    $ctl.WaitForExit()
    if ($ctl.ExitCode -ne 0) { throw "Start failed, see $data\server.log" }
}

$env:PGPASSWORD = "ecodesign"
$exists = & "$bin\psql.exe" -h localhost -p 5434 -U ecodesign -d postgres -tAc `
    "SELECT 1 FROM pg_database WHERE datname = 'ecodesign'"
if ($exists -ne "1") {
    & "$bin\createdb.exe" -h localhost -p 5434 -U ecodesign ecodesign
    if ($LASTEXITCODE -ne 0) { throw "createdb failed" }
}
Write-Output "Database ready on localhost:5434"
