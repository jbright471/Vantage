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
# The operator documentation is not listed here: it lives under docs/,
# which TRACKED_PATHS expands in full.
FILES = [
    ".env.example",
    ".env.production.example",
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "SECURITY.md",
    ".security/findings.json",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SUPPORT.md",
    "ROADMAP.md",
    "pyproject.toml",
    "alembic.ini",
    "Dockerfile.backend.prod",
    "docker-compose.prod.yml",
    "docker-compose.ghcr.yml",
]

# Paths expanded through `git ls-files`, so only tracked content ships.
# `.github` is deliberately absent: CI workflows, the issue forms and the pull
# request template are useful in the repository and meaningless in a download.
TRACKED_PATHS = [
    "agent",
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

# Tracked documentation that belongs in the repository and not in a download.
# `docs` above expands in full, which shipped all of this to operators: the
# v1.0.0 bundle carried the release checklist, the acceptance evidence, the
# Show HN draft and a shot list for a promo video. Somebody unzipping Vantage
# to run it has no use for any of them, and their presence raises a reasonable
# question about what else in the archive is not meant for them.
#
# Security transparency is kept on purpose -- SECURITY.md, the threat model,
# the audit and the machine-readable findings all stay. What goes is process,
# internal records and marketing.
#
# A trailing slash excludes the whole directory; anything else is an exact
# repository-relative path.
NOT_FOR_OPERATORS = (
    "docs/releases/",  # rehearsal record, release notes, announcement drafts
    "docs/walkthrough/",  # video script and the scaffold for producing it
    "docs/RELEASE.md",  # the maintainer's release checklist
    "docs/RELEASE_ANNOUNCEMENT_TEMPLATE.md",
    "docs/SCREENSHOTS.md",  # how screenshots get captured for the docs
    "docs/architecture/V1_MULTI_NODE_ACCEPTANCE.md",  # internal acceptance evidence
    "docs/architecture/LATER_RESEARCH_DECISIONS.md",  # deferred decisions
    "docs/security/MTLS_RESEARCH.md",  # research, not shipped behaviour
    "docs/security/RELEASE_SECURITY_CHECKLIST.md",  # maintainer process
)


def is_for_operators(relative: str) -> bool:
    """Whether a tracked path belongs in a bundle somebody downloads to run."""
    path = relative.replace(os.sep, "/")
    return not any(
        path.startswith(excluded) if excluded.endswith("/") else path == excluded for excluded in NOT_FOR_OPERATORS
    )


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
    tracked = [relative for relative in git_tracked(TRACKED_PATHS) if is_for_operators(relative)]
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
