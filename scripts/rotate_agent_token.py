#!/usr/bin/env python3
"""Rotate the shared token a remote agent authenticates with.

Dry run by default; nothing is written until you pass --apply.

    python scripts/rotate_agent_token.py --env-file .env.production --apply

The token is not printed unless you pass --show-token.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import secrets
import sys

TOKEN_BYTES = 48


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
    if os.name == "posix":
        path.chmod(0o600)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env-file", default=".env.production")
    parser.add_argument("--token-name", default="VANTAGE_AGENT_SHARED_TOKEN")
    parser.add_argument("--apply", action="store_true", help="write the new token (default: dry run)")
    parser.add_argument("--show-token", action="store_true", help="print the value; only on a private terminal")
    args = parser.parse_args(argv)

    token = secrets.token_urlsafe(TOKEN_BYTES)
    env_path = Path(args.env_file)

    print("Generated new Vantage agent token.")
    if args.show_token:
        print(f"{args.token_name}={token}")
    else:
        print("Token value was not printed. Use --show-token only when your terminal output is private.")

    if args.apply:
        lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
        write_env_file(env_path, upsert(lines, args.token_name, token))
        print(f"Updated {env_path}.")
    else:
        print(f"Dry run only. Re-run with --apply to update {env_path}.")

    print()
    print("Rotation workflow:")
    print("1. Put the new token into the control-plane env file or secret store.")
    print("2. Put the same token into each remote agent env file.")
    print("3. Restart the control-plane backend.")
    print("4. Restart each vantage-agent service.")
    print("5. Verify /api/health/ready and each remote /health endpoint.")
    print("6. Delete any shell history, tickets, or notes that captured the old live token.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
