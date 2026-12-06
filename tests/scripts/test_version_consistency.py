"""The version the project declares must be the version it released.

v1.0.0 shipped with `pyproject.toml` and `frontend/package.json` both still
reading `0.1.0`. Nothing broke -- the tag, the images and the bundle all carry
the right version, because the release workflow takes it from the tag rather
than from either file. That is exactly why it drifted: the declared version was
load-bearing for nobody in the pipeline, so nothing noticed it was nine months
and one major release out of date.

It is load-bearing for readers, though. `pip show vantage` and the npm metadata
report it, the backend SBOM records `pkg:pypi/vantage@0.1.0`, and the bug
template asks reporters for a version. A project that calls itself 0.1.0 while
advertising a 1.0 release is telling two different stories about how finished
it is.

These tests make the declared versions follow the changelog, so cutting a
release section without bumping them fails here rather than on a release page.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[2]
RELEASED_VERSION = re.compile(r"^## \[(\d+\.\d+\.\d+)\]")


def newest_released_version() -> str:
    """The top numbered section of the changelog, skipping `[Unreleased]`."""
    for line in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines():
        match = RELEASED_VERSION.match(line)
        if match:
            return match.group(1)
    raise AssertionError("the changelog has no released version section")


def test_the_backend_declares_the_released_version() -> None:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        declared = tomllib.load(handle)["project"]["version"]

    assert declared == newest_released_version(), (
        "pyproject.toml is what `pip show vantage` and the SBOM report; it has to match the release the changelog names"
    )


def test_the_frontend_declares_the_released_version() -> None:
    declared = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))["version"]

    assert declared == newest_released_version()


def test_the_lockfile_agrees_with_the_frontend_package() -> None:
    """`npm ci` fails outright when these two disagree, so keep them together."""
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))

    assert lock["version"] == package["version"]
    assert lock["packages"][""]["version"] == package["version"]


def test_the_backend_and_frontend_agree() -> None:
    """Stated separately from the changelog checks.

    If the changelog parse ever breaks, the two halves of the product should
    still not be allowed to drift apart from each other.
    """
    with (ROOT / "pyproject.toml").open("rb") as handle:
        backend = tomllib.load(handle)["project"]["version"]
    frontend = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))["version"]

    assert backend == frontend
