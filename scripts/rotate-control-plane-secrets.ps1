# Thin wrapper around scripts/rotate_control_plane_secrets.py, which holds the
# logic and runs on any platform. Kept so existing PowerShell invocations and
# docs still work.
param(
    [string]$EnvFile = ".env",
    [switch]$Apply,
    [switch]$IncludeAgentSharedToken,
    [switch]$AgentSharedTokenOnly,
    [switch]$IncludeAuditSigningKey,
    [switch]$ShowSecrets
)

$ErrorActionPreference = "Stop"

$arguments = @(
    (Join-Path $PSScriptRoot "rotate_control_plane_secrets.py"),
    "--env-file", $EnvFile
)
if ($Apply) { $arguments += "--apply" }
if ($IncludeAgentSharedToken) { $arguments += "--include-agent-shared-token" }
if ($AgentSharedTokenOnly) { $arguments += "--agent-shared-token-only" }
if ($IncludeAuditSigningKey) { $arguments += "--include-audit-signing-key" }
if ($ShowSecrets) { $arguments += "--show-secrets" }

python @arguments
exit $LASTEXITCODE
