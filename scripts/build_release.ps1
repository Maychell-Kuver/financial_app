<#
.SYNOPSIS
  Builds the onedir exe, smoke-tests it and zips it for GitHub Releases.

.DESCRIPTION
  uv sync -> pyinstaller financas.spec -> scripts/smoke_exe.ps1 -> zip.
  Output: dist/financas-v<version>-win64.zip, version read from
  apps/desktop/pyproject.toml. Publishing is manual: create a release on GitHub
  (tag v<version>) and attach the zip. Optional, with the GitHub CLI:
    gh release create v<version> dist/financas-v<version>-win64.zip --title "v<version>"

.EXAMPLE
  ./scripts/build_release.ps1
#>
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $root

function Invoke-Step([string]$Label, [scriptblock]$Action) {
    Write-Host "==> $Label" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit $LASTEXITCODE)" }
}

function Get-DesktopVersion {
    $line = Select-String -Path "apps/desktop/pyproject.toml" -Pattern '^version\s*=\s*"([^"]+)"' | Select-Object -First 1
    if (-not $line) { throw "version not found in apps/desktop/pyproject.toml" }
    return $line.Matches[0].Groups[1].Value
}

$version = Get-DesktopVersion
$zip = Join-Path $root "dist\financas-v$version-win64.zip"

Invoke-Step "uv sync" { uv sync }
Invoke-Step "pyinstaller" { uv run pyinstaller financas.spec --noconfirm }
Invoke-Step "smoke test" { ./scripts/smoke_exe.ps1 }

if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "dist\financas" -DestinationPath $zip
Write-Host "Release ready: $zip" -ForegroundColor Green
