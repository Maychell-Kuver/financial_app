<#
.SYNOPSIS
  Smoke test for the onedir build: runs financas.exe from a clean temp folder.

.DESCRIPTION
  Copies dist/financas to a temp dir (no Python/uv involved at runtime), starts
  the exe, waits, then checks: process still alive, financas.db and financas.log
  created next to the exe, no ERROR/Traceback in the log, and the first-launch
  seed present. Exits non-zero on any failure.

.EXAMPLE
  ./scripts/smoke_exe.ps1
  ./scripts/smoke_exe.ps1 -WaitSeconds 15
#>
param(
    [string]$DistDir = (Join-Path $PSScriptRoot "..\dist\financas"),
    [int]$WaitSeconds = 10
)

$ErrorActionPreference = "Stop"

function Fail([string]$Message) {
    Write-Host "SMOKE FAIL: $Message" -ForegroundColor Red
    exit 1
}

function Get-SeedCounts([string]$DbPath) {
    # Read-only query through the project's Python (the dev machine has uv; the exe does not need it).
    $code = "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);" +
        "print(c.execute('select count(*) from category').fetchone()[0], " +
        "c.execute('select count(*) from person').fetchone()[0], " +
        "c.execute('select count(*) from payment_method').fetchone()[0])"
    return (& uv run python -c $code $DbPath | Out-String).Trim()
}

if (-not (Test-Path (Join-Path $DistDir "financas.exe"))) { Fail "financas.exe not found in $DistDir" }

$work = Join-Path $env:TEMP ("financas-smoke-" + [guid]::NewGuid().ToString("N"))
Copy-Item -Recurse $DistDir $work
$proc = Start-Process -FilePath (Join-Path $work "financas.exe") -WorkingDirectory $work -PassThru

try {
    Start-Sleep -Seconds $WaitSeconds
    if ($proc.HasExited) { Fail "process exited early with code $($proc.ExitCode)" }

    $db = Join-Path $work "financas.db"
    $log = Join-Path $work "financas.log"
    if (-not (Test-Path $db)) { Fail "financas.db was not created next to the exe" }
    if (-not (Test-Path $log)) { Fail "financas.log was not created next to the exe" }
    if (Select-String -Path $log -Pattern "ERROR|Traceback" -Quiet) { Fail "errors in financas.log" }

    $counts = Get-SeedCounts $db
    if ($counts -ne "5 1 3") { Fail "unexpected seed (categories people payment_methods) = '$counts', expected '5 1 3'" }
    Write-Host "SMOKE OK: exe alive, db+log created, seed = $counts" -ForegroundColor Green
}
finally {
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    Start-Sleep -Seconds 1
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
