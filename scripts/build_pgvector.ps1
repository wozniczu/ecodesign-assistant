# Development without Docker: copies the installed PostgreSQL 17 to .pg and compiles pgvector
# into the copy. The installed PostgreSQL is not changed. Needs Visual Studio with C++.
$ErrorActionPreference = "Stop"
$version = "v0.8.7"
$root = Split-Path $PSScriptRoot -Parent
$pg = Join-Path $root ".pg"
$installed = "$env:ProgramFiles\PostgreSQL\17"
if (-not (Test-Path "$installed\bin\initdb.exe")) { throw "PostgreSQL 17 not found in $installed" }
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -property installationPath
if (-not $vs) { throw "Visual Studio not found" }

New-Item -ItemType Directory -Force $pg | Out-Null
foreach ($part in "bin", "lib", "share", "include") {
    Copy-Item "$installed\$part" $pg -Recurse -Force
}
if (-not (Test-Path "$pg\pgvector-src")) {
    git clone --quiet --depth 1 --branch $version https://github.com/pgvector/pgvector "$pg\pgvector-src"
    if ($LASTEXITCODE -ne 0) { throw "Download of pgvector failed" }
}
$env:PGROOT = $pg
$make = "nmake /NOLOGO /F Makefile.win"
cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul && cd /d `"$pg\pgvector-src`" && $make && $make install"
if ($LASTEXITCODE -ne 0) { throw "Build of pgvector failed" }
Write-Output "PostgreSQL with pgvector is ready in $pg"
