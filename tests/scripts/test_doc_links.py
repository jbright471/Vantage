"""Every relative link in the documentation has to resolve.

Docs get moved and renamed; links do not follow on their own. A dead link in
GETTING_STARTED is a reader who stops reading, so this fails the build rather
than waiting for someone to notice.

Only repository-relative links are checked. External URLs are not fetched --
that would make the suite depend on the network and on other people's uptime.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[2]

# [text](target) but not ![image](target) handled separately; both are checked.
LINK = re.compile(r"!?\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)(?:\s+\"[^\"]*\")?\)")

SKIP_PREFIXES = ("http://", "https://", "mailto:", "#", "tel:")


def tracked_markdown() -> list[Path]:
    listing = subprocess.run(
        ["git", "ls-files", "*.md"], capture_output=True, text=True, check=True, cwd=ROOT
    ).stdout.split()
    # The product microsite is generated HTML content, not prose with doc links.
    return [ROOT / name for name in listing if not name.startswith("docs/product/")]


def anchors_in(path: Path) -> set[str]:
    """GitHub's heading slugs, well enough for the headings this repo writes."""
    slugs = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            continue
        heading = line.lstrip("#").strip()
        slug = re.sub(r"[^\w\- ]", "", heading).strip().lower().replace(" ", "-")
        if slug:
            slugs.add(slug)
    return slugs


def links_in(path: Path) -> list[tuple[int, str]]:
    found = []
    text = path.read_text(encoding="utf-8")
    # Skip fenced code: a link-shaped string in an example is not a link.
    text = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    for match in LINK.finditer(text):
        line_number = text[: match.start()].count("\n") + 1
        found.append((line_number, match.group("target")))
    return found


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the checkout to list tracked docs")
def test_every_relative_documentation_link_resolves() -> None:
    broken: list[str] = []
    for path in tracked_markdown():
        for line_number, target in links_in(path):
            if target.startswith(SKIP_PREFIXES):
                continue
            file_part, _, anchor = target.partition("#")
            if not file_part:
                continue
            resolved = (path.parent / unquote(file_part)).resolve()
            where = f"{path.relative_to(ROOT)}:{line_number}"
            if not resolved.exists():
                broken.append(
                    f"{where}: {target} -> missing {resolved.relative_to(ROOT) if ROOT in resolved.parents else resolved}"
                )
                continue
            if anchor and resolved.suffix == ".md" and anchor.lower() not in anchors_in(resolved):
                broken.append(f"{where}: {target} -> no such heading in {resolved.name}")
    assert not broken, "Broken documentation links:\n" + "\n".join(broken)


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the checkout to list tracked docs")
def test_the_repository_root_stays_navigable() -> None:
    """A newcomer should meet a short root, not a wall of markdown.

    Everything else belongs under docs/, reachable from the README's index.
    """
    allowed = {
        "README.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "CODE_OF_CONDUCT.md",
        "SECURITY.md",
        "SUPPORT.md",
        "ROADMAP.md",
    }
    listing = subprocess.run(
        ["git", "ls-files", "*.md"], capture_output=True, text=True, check=True, cwd=ROOT
    ).stdout.split()
    at_root = {name for name in listing if "/" not in name}

    assert at_root <= allowed, f"Move these under docs/: {sorted(at_root - allowed)}"
