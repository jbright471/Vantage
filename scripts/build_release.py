#!/usr/bin/env python3
"""Build a shareable Vantage release bundle from tracked source files.

    python scripts/build_release.py --version v1.0.0

Writes dist/releases/vantage-<version>.zip and SHA256SUMS.txt. Only files git
tracks are included, so an untracked .env or local database cannot leak into a
bundle you publish.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent

# Individual files copied whether or not git tracks them, if present.
FILES = [
    ".env.example",
    ".env.production.example",
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "ARCHITECTURE.md",
    "AGENT_CONTRACT.md",
    "GETTING_STARTED.md",
    "OPERATIONS.md",
    "OPERATOR_GUIDE.md",
    "PORTAINER.md",
    "RELEASE.md",
    "RELEASE_ANNOUNCEMENT_TEMPLATE.md",
    "LOCAL_NODE_AGENT.md",
    "SECURITY.md",
    "SECURITY_AUDIT.md",
    ".security/findings.json",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SUPPORT.md",
    "SCREENSHOTS.md",
    "ROADMAP.md",
    "pyproject.toml",
    "alembic.ini",
    "Dockerfile.backend.prod",
    "docker-compose.prod.yml",
    "docker-compose.ghcr.yml",
]

# Paths expanded through `git ls-files`, so only tracked content ships.
TRACKED_PATHS = [
    "agent",
    ".github",
    "backend",
    "config",
    "deploy/agent",
    "docs",
    "frontend/src",
    "frontend/public",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/Dockerfile.prod",
    "frontend/nginx.conf",
    "frontend/index.html",
    "frontend/tsconfig.json",
    "frontend/tsconfig.app.json",
    "frontend/tsconfig.node.json",
    "frontend/vite.config.ts",
    "migrations",
    "scripts",
]

RELEASE_NOTES = """# Vantage Release Bundle

Version: {version}

This bundle is safe to share. It includes production Compose assets, source code
required for image builds, generic sample config, remote-agent installer assets,
migrations, and operator documentation.

Before deployment:

1. Copy `.env.production.example` to `.env.production`.
2. Run `python scripts/rotate_agent_token.py --env-file .env.production --apply`.
3. Run `python scripts/rotate_control_plane_secrets.py --env-file .env.production --apply
   --include-audit-signing-key`.
4. Preserve `VANTAGE_AUDIT_SIGNING_KEY` after setup so previously exported signed
   audit bundles remain verifiable.
5. Optionally generate and set `VANTAGE_EXTERNAL_API_TOKEN` before connecting n8n
   or scripts.
6. Edit `config/vantage.bootstrap.toml` for your node names and agent URLs.
7. Run `python scripts/check_setup.py --env-file .env.production`.
8. Start with `docker compose -f docker-compose.prod.yml --env-file .env.production up --build -d`.

Every script above has a `.ps1` wrapper beside it if you prefer PowerShell.
"""


def git_tracked(paths: list[str]) -> list[str]:
    if shutil.which("git") is None:
        raise SystemExit("git is required to build a release bundle from tracked source files")
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--", *paths],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"git ls-files failed: {result.stderr.strip()}")
    return sorted({line for line in result.stdout.splitlines() if line})


def copy_into(staging: Path, relative: str) -> bool:
    source = ROOT / relative
    if not source.is_file():
        return False
    destination = staging / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return True


def build_zip(staging: Path, zip_path: Path) -> None:
    """Zip the staging tree, dotfiles included, in a stable order."""
    members: list[tuple[Path, str]] = []
    for directory, subdirectories, filenames in os.walk(staging):
        subdirectories.sort()
        for filename in sorted(filenames):
            absolute = Path(directory) / filename
            members.append((absolute, str(absolute.relative_to(staging)).replace(os.sep, "/")))
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for absolute, arcname in members:
            archive.write(absolute, arcname)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="")
    parser.add_argument("--output-dir", default="dist/releases")
    args = parser.parse_args(argv)

    version = (
        args.version or os.environ.get("GITHUB_REF_NAME") or ("dev-" + datetime.now(UTC).strftime("%Y%m%d-%H%M%S"))
    )
    safe_version = re.sub(r"[^A-Za-z0-9._-]", "-", version)

    release_root = ROOT / args.output_dir
    staging = release_root / f"vantage-{safe_version}"
    zip_path = release_root / f"vantage-{safe_version}.zip"
    checksums_path = release_root / "SHA256SUMS.txt"

    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    copied = sum(copy_into(staging, relative) for relative in FILES)
    tracked = git_tracked(TRACKED_PATHS)
    copied += sum(copy_into(staging, relative) for relative in tracked)

    # Ship the example bootstrap config as the live one so a bundle never
    # carries real node names or agent URLs.
    example = ROOT / "config/vantage.bootstrap.example.toml"
    if example.is_file():
        destination = staging / "config/vantage.bootstrap.toml"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(example, destination)

    (staging / "RELEASE_NOTES.md").write_text(RELEASE_NOTES.format(version=version), encoding="utf-8")

    zip_path.unlink(missing_ok=True)
    build_zip(staging, zip_path)

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    checksums_path.write_text(f"{digest}  {zip_path.name}\n", encoding="ascii")

    print(f"Release bundle: {zip_path} ({copied} files, {zip_path.stat().st_size // 1024} KiB)")
    print(f"Checksums: {checksums_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
