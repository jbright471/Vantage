# Thin wrapper around scripts/check_setup.py, which holds the logic and runs on
# any platform. Kept so existing PowerShell invocations and docs still work.
param(
    [string]$ComposeFile = "docker-compose.prod.yml",
    [string]$BootstrapConfig = "config/vantage.bootstrap.toml",
    [string]$ControlPlaneUrl = "http://127.0.0.1:5173",
    [string]$RemoteAgentUrl = "",
    [string]$AgentTokenEnv = "VANTAGE_AGENT_SHARED_TOKEN",
    [string]$AgentAuthModeEnv = "VANTAGE_AGENT_AUTH_MODE",
    [string]$AgentKeyIdEnv = "VANTAGE_AGENT_KEY_ID",
    [string]$AuditSigningKeyEnv = "VANTAGE_AUDIT_SIGNING_KEY",
    [string]$ExternalApiTokenEnv = "VANTAGE_EXTERNAL_API_TOKEN",
    [string]$ControlPlaneTokenEnv = "VANTAGE_CONTROL_PLANE_TOKEN",
    [string]$SessionSigningKeyEnv = "VANTAGE_SESSION_SIGNING_KEY",
    [string]$EnvFile = ".env",
    [string]$SqlitePath = ""
)

$ErrorActionPreference = "Stop"

$arguments = @(
    (Join-Path $PSScriptRoot "check_setup.py"),
    "--compose-file", $ComposeFile,
    "--bootstrap-config", $BootstrapConfig,
    "--control-plane-url", $ControlPlaneUrl,
    "--env-file", $EnvFile,
    "--agent-token-env", $AgentTokenEnv,
    "--agent-auth-mode-env", $AgentAuthModeEnv,
    "--agent-key-id-env", $AgentKeyIdEnv,
    "--audit-signing-key-env", $AuditSigningKeyEnv,
    "--external-api-token-env", $ExternalApiTokenEnv,
    "--control-plane-token-env", $ControlPlaneTokenEnv,
    "--session-signing-key-env", $SessionSigningKeyEnv
)
if ($RemoteAgentUrl) { $arguments += @("--remote-agent-url", $RemoteAgentUrl) }
if ($SqlitePath) { $arguments += @("--sqlite-path", $SqlitePath) }

python @arguments
exit $LASTEXITCODE
