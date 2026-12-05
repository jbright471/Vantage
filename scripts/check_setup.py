#!/usr/bin/env python3
"""Check that a Vantage deployment is configured correctly before you start it.

Runs anywhere Python 3.11+ does, with no third-party packages, so an operator can
verify a release bundle without installing the backend first.

    python scripts/check_setup.py --env-file .env.production
    python scripts/check_setup.py --remote-agent-url http://192.0.2.20:9110

Exits 1 if any check fails. Warnings do not fail the run.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
from urllib.parse import urlsplit
import urllib.request

# urllib.error.URLError is itself an OSError; both are listed for the reader.
UNREACHABLE = (urllib.error.URLError, OSError, ValueError)

TRUTHY = {"1", "true", "yes", "on"}
# Any variable whose name reads like a credential. Deliberately broad: a
# false positive costs a placeholder in a subprocess, a miss leaks a secret.
SECRET_NAME = re.compile(r"TOKEN|SECRET|KEY|PASSWORD|CREDENTIAL|PASSPHRASE", re.IGNORECASE)
VALID_AUTH_MODES = {"bearer", "hmac", "bearer_or_hmac"}
PLACEHOLDER_PREFIX = "setup-check-placeholder-token"
PLACEHOLDER_VALUE = f"{PLACEHOLDER_PREFIX}-0000000000000000"
MIN_SECRET_LENGTH = 32
HTTP_TIMEOUT_SECONDS = 5


class Report:
    """Collects check results and decides the exit code."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []

    def _emit(self, marker: str, name: str, detail: str) -> None:
        line = f"[{marker}] {name}"
        if detail:
            line = f"{line} - {detail}"
        print(line)

    def ok(self, name: str, detail: str = "") -> None:
        self._emit("OK", name, detail)

    def warn(self, name: str, detail: str) -> None:
        self.warnings.append(f"{name}: {detail}")
        self._emit("WARN", name, detail)

    def fail(self, name: str, detail: str) -> None:
        self.failures.append(f"{name}: {detail}")
        self._emit("FAIL", name, detail)


def read_env_file(path: Path) -> dict[str, str]:
    """Parse a dotenv file well enough for the keys this script inspects.

    Deliberately not a full dotenv implementation: no interpolation, no export
    prefixes, no multi-line values. Those would change what the operator thinks
    is configured versus what Compose actually loads.
    """
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        value = value.strip()
        if not name.replace("_", "a").isalnum() or name[0].isdigit():
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name] = value
    return values


def looks_placeholder(value: str) -> bool:
    return value.startswith(PLACEHOLDER_PREFIX)


# --- Remote-agent HMAC -------------------------------------------------------
# Mirrors agent/app/auth.py, which is the source of truth. tests/backend/
# test_check_setup.py asserts the two stay in step, so a change there fails CI
# rather than silently breaking this script.


def canonical_message(method: str, path: str, timestamp: str, nonce: str, body_sha256: str) -> str:
    return "\n".join([method.upper(), path, timestamp, nonce, body_sha256])


def agent_hmac_headers(method: str, path: str, signing_key: str, key_id: str = "", body: bytes = b"") -> dict[str, str]:
    timestamp = str(int(time.time()))
    nonce = base64.urlsafe_b64encode(secrets.token_bytes(18)).decode("ascii").rstrip("=")
    message = canonical_message(method, path, timestamp, nonce, hashlib.sha256(body).hexdigest())
    signature = hmac.new(signing_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    headers = {
        "X-Vantage-Timestamp": timestamp,
        "X-Vantage-Nonce": nonce,
        "X-Vantage-Signature": signature,
    }
    if key_id:
        headers["X-Vantage-Key-Id"] = key_id
    return headers


def get_json(url: str, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:  # noqa: S310 - operator-supplied URL
        return json.loads(response.read().decode("utf-8"))


# --- Checks ------------------------------------------------------------------


def check_docker(report: Report) -> None:
    docker = shutil.which("docker")
    if docker is None:
        report.fail("Docker CLI", "docker was not found on PATH")
        return
    version = subprocess.run([docker, "--version"], capture_output=True, text=True, check=False)
    if version.returncode != 0:
        report.fail("Docker CLI", "docker is on PATH but `docker --version` failed")
        return
    report.ok("Docker CLI", version.stdout.strip())

    # The PowerShell original swallowed this: a failing native command only
    # raises on PowerShell 7.4+, so an unreachable daemon could report OK.
    info = subprocess.run([docker, "info"], capture_output=True, text=True, check=False)
    if info.returncode != 0:
        report.fail("Docker daemon", "Docker is installed but the daemon is not reachable")
    else:
        report.ok("Docker daemon", "daemon is reachable")


def check_compose(report: Report, compose_file: Path, placeholder_names: list[str]) -> None:
    if not compose_file.is_file():
        report.fail("Compose config", f"{compose_file} not found")
        return
    if shutil.which("docker") is None:
        report.warn("Compose config", "skipped; docker is not on PATH")
        return
    # Compose needs these variables to exist so interpolation resolves; it does
    # not need their real values. Every secret-looking name is replaced with a
    # placeholder, so a Compose error message echoed into this report cannot
    # carry a live secret out of the operator's environment.
    env = {name: value for name, value in os.environ.items() if not SECRET_NAME.search(name)}
    for name in os.environ:
        if SECRET_NAME.search(name):
            env[name] = PLACEHOLDER_VALUE
    for name in placeholder_names:
        env.setdefault(name, PLACEHOLDER_VALUE)
    result = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "config", "--quiet"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if result.returncode == 0:
        report.ok("Compose config", str(compose_file))
    else:
        detail = (result.stderr or result.stdout).strip().splitlines()
        report.fail("Compose config", detail[-1] if detail else f"docker compose config exited {result.returncode}")


def check_secret(
    report: Report,
    name: str,
    label: str,
    value: str,
    *,
    missing_is_fatal: bool,
    weak_is_fatal: bool,
    missing_detail: str = "",
) -> None:
    """Report on one secret.

    Missing and weak are graded separately because they are not the same
    problem: a control-plane token that is merely short still fails the
    deployment, while an unset audit signing key only disables one feature.

    `name` is the environment variable's NAME and is meant to be printed -- an
    operator cannot fix a setting this does not identify, and the names are
    public in .env.example. `value` is its contents and is only ever measured,
    never emitted. CodeQL's py/clear-text-logging-sensitive-data flags the two
    as one because the identifier contains "token"; see the dismissed alerts
    on the pull request that introduced this file.
    """
    if not value.strip():
        detail = missing_detail or f"{name} is not set"
        (report.fail if missing_is_fatal else report.warn)(label, detail)
        return
    if looks_placeholder(value) or len(value) < MIN_SECRET_LENGTH:
        if weak_is_fatal:
            report.fail(label, f"{name} must be a non-placeholder value of at least {MIN_SECRET_LENGTH} characters")
        else:
            report.warn(label, f"{name} is set but looks weak or placeholder-like")
        return
    report.ok(label, f"{name} is set")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--compose-file", default="docker-compose.prod.yml")
    parser.add_argument("--bootstrap-config", default="config/vantage.bootstrap.toml")
    parser.add_argument("--control-plane-url", default="http://127.0.0.1:5173")
    parser.add_argument("--remote-agent-url", default="")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--sqlite-path", default="")
    parser.add_argument("--agent-token-env", default="VANTAGE_AGENT_SHARED_TOKEN")
    parser.add_argument("--agent-auth-mode-env", default="VANTAGE_AGENT_AUTH_MODE")
    parser.add_argument("--agent-key-id-env", default="VANTAGE_AGENT_KEY_ID")
    parser.add_argument("--audit-signing-key-env", default="VANTAGE_AUDIT_SIGNING_KEY")
    parser.add_argument("--external-api-token-env", default="VANTAGE_EXTERNAL_API_TOKEN")
    parser.add_argument("--control-plane-token-env", default="VANTAGE_CONTROL_PLANE_TOKEN")
    parser.add_argument("--session-signing-key-env", default="VANTAGE_SESSION_SIGNING_KEY")
    args = parser.parse_args(argv)

    file_values = read_env_file(Path(args.env_file))

    def configured(name: str) -> str:
        return os.environ.get(name) or file_values.get(name, "")

    report = Report()

    check_docker(report)
    check_compose(
        report,
        Path(args.compose_file),
        [args.agent_token_env, args.control_plane_token_env, args.session_signing_key_env],
    )

    agent_token = configured(args.agent_token_env)
    check_secret(report, args.agent_token_env, "Agent token", agent_token, missing_is_fatal=True, weak_is_fatal=False)

    control_plane_token = configured(args.control_plane_token_env)
    check_secret(
        report,
        args.control_plane_token_env,
        "Control-plane token",
        control_plane_token,
        missing_is_fatal=True,
        weak_is_fatal=True,
    )

    session_key = configured(args.session_signing_key_env)
    check_secret(
        report,
        args.session_signing_key_env,
        "Session signing key",
        session_key,
        missing_is_fatal=True,
        weak_is_fatal=True,
    )
    if session_key and session_key == control_plane_token:
        report.fail("Session signing key", "do not reuse the operator token as the session signing key")

    # Resolved to one of the known modes before it is reported. Echoing the raw
    # value back would print whatever the env file holds under that name.
    auth_mode = next(
        (mode for mode in VALID_AUTH_MODES if mode == (configured(args.agent_auth_mode_env) or "hmac").strip().lower()),
        "",
    )
    if auth_mode:
        report.ok("Agent auth mode", f"{args.agent_auth_mode_env}={auth_mode}")
    else:
        report.fail(
            "Agent auth mode",
            f"{args.agent_auth_mode_env} is not one of {', '.join(sorted(VALID_AUTH_MODES))}",
        )
        auth_mode = "hmac"

    check_secret(
        report,
        args.audit_signing_key_env,
        "Audit signing key",
        configured(args.audit_signing_key_env),
        missing_is_fatal=False,
        weak_is_fatal=False,
        missing_detail=f"{args.audit_signing_key_env} is not set; signed audit bundle export will be unavailable",
    )
    check_secret(
        report,
        args.external_api_token_env,
        "External API token",
        configured(args.external_api_token_env),
        missing_is_fatal=False,
        weak_is_fatal=False,
        missing_detail=(
            f"{args.external_api_token_env} is not set; protected integration automation routes will return HTTP 503"
        ),
    )

    webhook_configured = any(
        configured(name) for name in ("VANTAGE_WEBHOOK_URL", "VANTAGE_SLACK_WEBHOOK_URL", "VANTAGE_DISCORD_WEBHOOK_URL")
    )
    if webhook_configured and not configured("VANTAGE_WEBHOOK_ALLOWED_HOSTS").strip():
        report.fail(
            "Webhook allowlist",
            "webhook URL configured but VANTAGE_WEBHOOK_ALLOWED_HOSTS is empty; dispatch will fail closed",
        )

    if Path(args.bootstrap_config).is_file():
        report.ok("Bootstrap config", args.bootstrap_config)
    else:
        report.fail("Bootstrap config", f"{args.bootstrap_config} not found")

    if configured("VANTAGE_DEMO_MODE").lower() in TRUTHY:
        report.warn("Demo mode", "VANTAGE_DEMO_MODE is enabled; disable it for production deployments")

    if args.sqlite_path:
        parent = Path(args.sqlite_path).parent or Path(".")
        if parent.is_dir():
            report.ok("SQLite path", f"parent exists: {parent}")
        else:
            report.fail("SQLite path", f"parent directory does not exist: {parent}")
    else:
        report.warn("SQLite path", "not provided; production Compose uses the vantage_data volume")

    try:
        ready = get_json(f"{args.control_plane_url.rstrip('/')}/api/health/ready")
        report.ok("Control-plane readiness", f"status={ready.get('status')}")
    except UNREACHABLE:
        report.warn("Control-plane readiness", f"not reachable yet at {args.control_plane_url}")

    if args.remote_agent_url:
        health_url = f"{args.remote_agent_url.rstrip('/')}/health"
        headers: dict[str, str] = {}
        if agent_token:
            if auth_mode in {"hmac", "bearer_or_hmac"}:
                headers = agent_hmac_headers(
                    "GET",
                    urlsplit(health_url).path or "/",
                    agent_token,
                    configured(args.agent_key_id_env),
                )
            else:
                headers["Authorization"] = f"Bearer {agent_token}"
        try:
            health = get_json(health_url, headers)
            report.ok(
                "Remote agent",
                f"status={health.get('status')}, node_id={health.get('node_id')}, auth={auth_mode}",
            )
        except UNREACHABLE:
            report.fail("Remote agent", f"failed authenticated health check at {args.remote_agent_url}")
    else:
        report.warn("Remote agent", "not checked; pass --remote-agent-url http://<remote-agent-ip>:9110")

    if report.failures:
        print("\nSetup check failed:")
        for failure in report.failures:
            print(f"- {failure}")
        return 1

    print(f"\nSetup check completed with {len(report.warnings)} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
