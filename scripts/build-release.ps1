# Thin wrapper around scripts/build_release.py, which holds the logic and runs
# on any platform. Kept so existing PowerShell invocations and docs still work.
param(
    [string]$Version = "",
    [string]$OutputDir = "dist/releases"
)

$ErrorActionPreference = "Stop"

$arguments = @(
    (Join-Path $PSScriptRoot "build_release.py"),
    "--output-dir", $OutputDir
)
if ($Version) { $arguments += @("--version", $Version) }

python @arguments
exit $LASTEXITCODE
