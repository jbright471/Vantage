#!/usr/bin/env python3
"""Rotate the control-plane secrets in an env file.

Dry run by default; nothing is written until you pass --apply.

    python scripts/rotate_control_plane_secrets.py --env-file .env.production --apply
    python scripts/rotate_control_plane_secrets.py --apply --include-audit-signing-key

Secret values are not printed unless you pass --show-secrets.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import secrets
import sys

TOKEN_BYTES = 48

CONTROL_PLANE_TOKEN = "VANTAGE_CONTROL_PLANE_TOKEN"
SESSION_SIGNING_KEY = "VANTAGE_SESSION_SIGNING_KEY"
AGENT_SHARED_TOKEN = "VANTAGE_AGENT_SHARED_TOKEN"
AUDIT_SIGNING_KEY = "VANTAGE_AUDIT_SIGNING_KEY"


def upsert(lines: list[str], name: str, value: str) -> list[str]:
    """Set `name` to `value`, leaving no stale assignment behind.

    A dotenv file can carry the same key twice, and Compose, python-dotenv and
    this project's own reader all take the LAST assignment. Replacing only the
    first would report a successful rotation while the deployment kept serving
    on the old secret, so later duplicates are dropped rather than left behind.
    """
    prefix = f"{name}="
    replaced = False
    result: list[str] = []
    for line in lines:
        if line.lstrip().startswith(prefix):
            if replaced:
                continue
            result.append(f"{name}={value}")
            replaced = True
        else:
            result.append(line)
    if not replaced:
        result.append(f"{name}={value}")
    return result


def write_env_file(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # The file now holds live secrets. Windows inherits directory ACLs and has
    # no equivalent, so this is a POSIX-only tightening.
    if os.name == "posix":
        path.chmod(0o600)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--apply", action="store_true", help="write the new values (default: dry run)")
    parser.add_argument("--include-agent-shared-token", action="store_true")
    parser.add_argument("--agent-shared-token-only", action="store_true")
    parser.add_argument("--include-audit-signing-key", action="store_true")
    parser.add_argument("--show-secrets", action="store_true", help="print values; only on a private terminal")
    args = parser.parse_args(argv)

    rotate_agent = args.include_agent_shared_token or args.agent_shared_token_only
    rotate_control_plane = not args.agent_shared_token_only

    generated: dict[str, str] = {}
    labels: list[str] = []
    if rotate_control_plane:
        generated[CONTROL_PLANE_TOKEN] = secrets.token_urlsafe(TOKEN_BYTES)
        generated[SESSION_SIGNING_KEY] = secrets.token_urlsafe(TOKEN_BYTES)
        labels += ["control-plane", "session"]
    if rotate_agent:
        generated[AGENT_SHARED_TOKEN] = secrets.token_urlsafe(TOKEN_BYTES)
        labels.append("agent-shared")
    if args.include_audit_signing_key:
        generated[AUDIT_SIGNING_KEY] = secrets.token_urlsafe(TOKEN_BYTES)
        labels.append("audit-signing")

    summary = ", ".join(labels) + " secrets"
    env_path = Path(args.env_file)

    if args.apply:
        lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
        for name, value in generated.items():
            lines = upsert(lines, name, value)
        write_env_file(env_path, lines)
        print(f"Updated {env_path} with {summary}.")
    else:
        print(f"Generated {summary} (dry run; values were not written).")
        print(f"Re-run with --apply to update {env_path}.")

    if args.show_secrets:
        for name, value in generated.items():
            print(f"{name}={value}")
    else:
        print("Secret values were not printed. Use --show-secrets only when your terminal output is private.")

    if args.agent_shared_token_only:
        print("Restart the Vantage backend and update each remote agent after applying the new value.")
    else:
        print("Restart Vantage after applying the new values; existing browser sessions will be invalidated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
