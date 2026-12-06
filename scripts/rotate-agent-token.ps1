# Thin wrapper around scripts/rotate_agent_token.py, which holds the logic and
# runs on any platform. Kept so existing PowerShell invocations and docs work.
param(
    [string]$EnvFile = ".env.production",
    [string]$TokenName = "VANTAGE_AGENT_SHARED_TOKEN",
    [switch]$Apply,
    [switch]$ShowToken
)

$ErrorActionPreference = "Stop"

$arguments = @(
    (Join-Path $PSScriptRoot "rotate_agent_token.py"),
    "--env-file", $EnvFile,
    "--token-name", $TokenName
)
if ($Apply) { $arguments += "--apply" }
if ($ShowToken) { $arguments += "--show-token" }

python @arguments
exit $LASTEXITCODE
