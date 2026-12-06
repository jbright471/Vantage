"""Files that run on Linux must not carry Windows line endings.

A clean install of the v1.0.0 bundle on Linux Mint failed on the installer's
second line:

    deploy/agent/install.sh: line 2: set: pipefail: invalid option name

bash had read `set -euo pipefail\\r`, and `pipefail\\r` is not an option. The
shebang carries the same carriage return, so running the script directly fails
with a bad interpreter rather than anything that names the real cause.

Nothing in the repository was wrong: git stores these files with LF. The bundle
was built on Windows, where `core.autocrlf` had written CRLF into the working
tree, and `build_release.py` copies the working tree. `.gitattributes` now
pins `eol=lf` for the files that are executed or sourced on Linux, and this
test fails if one of them ever carries a CR again -- on any contributor's
machine, whichever platform they are on.
"""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]

# The same set `.gitattributes` pins. Kept here deliberately rather than parsed
# from that file: if the two disagree, one of them is wrong and this should say
# so instead of agreeing with whatever is there.
MUST_BE_LF = (
    lambda name: name.endswith(".sh"),
    lambda name: Path(name).name.startswith("Dockerfile"),
    lambda name: Path(name).name in {".env.example", ".env.production.example"},
)


def tracked_files() -> list[str]:
    result = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return result.stdout.split()


def linux_executed_files() -> list[str]:
    return [name for name in tracked_files() if any(matches(name) for matches in MUST_BE_LF)]


def test_the_set_is_not_empty() -> None:
    """A rename or a move must not quietly empty this guard out."""
    names = linux_executed_files()

    assert names, "no shell scripts, Dockerfiles or env templates found to check"
    assert "deploy/agent/install.sh" in names, "the agent installer is the file this exists for"


@pytest.mark.parametrize("name", linux_executed_files())
def test_no_carriage_returns(name: str) -> None:
    data = (ROOT / name).read_bytes()

    assert b"\r" not in data, (
        f"{name} carries a carriage return. bash reads `set -euo pipefail\\r` as an "
        f"invalid option and an env value gains a trailing CR. Check .gitattributes."
    )


def test_gitattributes_pins_the_line_ending() -> None:
    """Without this, a Windows checkout reintroduces the problem silently.

    The test above only sees the machine it runs on. The attribute is what makes
    every working tree agree, which is the actual fix.
    """
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")

    assert "*.sh text eol=lf" in attributes
    assert "Dockerfile* text eol=lf" in attributes
