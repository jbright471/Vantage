"""A bundle is what somebody downloads to run Vantage, not a copy of the repo.

The v1.0.0 bundle carried 38 markdown files. Among them: the maintainer's
release checklist, the internal multi-node acceptance evidence, the install
rehearsal record, the Show HN and Reddit drafts, a shot list for a promo video,
the CI workflows and the pull request template.

None of that is wrong to keep in the repository -- contributors need the
architecture notes, and the release process has to be written down somewhere.
It is wrong to put in an archive somebody extracts on a server to run the
thing, and its presence invites a fair question about what else in the download
was not meant for them.

Trimming it also found a real defect rather than just noise: `docs/RELEASE.md`
was two documents in one, and the half called "Operator Install From Bundle"
was the instructions the release notes told operators to follow. Excluding the
file wholesale would have removed them, so that half moved to `OPERATIONS.md`,
where operator documentation lives and which the bundle ships.

So these tests check both directions. Excluding things is easy; excluding the
wrong things is the failure that matters, and only the second half catches it.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from scripts.build_release import FILES, NOT_FOR_OPERATORS, TRACKED_PATHS, is_for_operators

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory) -> list[str]:
    """Build a real bundle once and return the paths inside it."""
    output = tmp_path_factory.mktemp("releases")
    result = subprocess.run(
        [sys.executable, "scripts/build_release.py", "--version", "test", "--output-dir", str(output)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"build_release.py failed: {result.stderr[-800:]}"

    archives = list(output.glob("*.zip"))
    assert len(archives) == 1, f"expected one bundle, got {archives}"
    with zipfile.ZipFile(archives[0]) as archive:
        return archive.namelist()


# --- what must not be in it ----------------------------------------------


def test_no_maintainer_documentation_ships(bundle: list[str]) -> None:
    """The regression, stated as the list it shipped."""
    leaked = [name for name in bundle if not is_for_operators(name)]

    assert leaked == [], f"the bundle carries documentation that is not for operators: {leaked}"


@pytest.mark.parametrize("excluded", NOT_FOR_OPERATORS)
def test_each_excluded_path_stays_out(bundle: list[str], excluded: str) -> None:
    present = [name for name in bundle if name == excluded or name.startswith(excluded)]

    assert present == [], f"{excluded} reached the bundle as {present}"


def test_the_repository_machinery_stays_out(bundle: list[str]) -> None:
    """CI workflows, issue forms and the PR template mean nothing in a download."""
    assert [name for name in bundle if name.startswith(".github/")] == []
    assert "tests" not in {name.split("/")[0] for name in bundle}


def test_the_exclusion_list_has_no_stale_entries() -> None:
    """A path that no longer exists excludes nothing, silently.

    Renaming or deleting one of these files would otherwise leave an entry that
    looks like it is still protecting the bundle while doing nothing at all.
    """
    missing = [entry for entry in NOT_FOR_OPERATORS if not (ROOT / entry).exists()]

    assert missing == [], f"these entries no longer match anything in the repository: {missing}"


# --- what must still be in it --------------------------------------------


def test_the_operator_install_instructions_ship(bundle: list[str]) -> None:
    """The defect the trim nearly introduced.

    `docs/RELEASE.md` is excluded, and it used to hold the bundle install
    steps. If they did not move, the bundle would tell an operator to read a
    file it does not contain.
    """
    assert "docs/OPERATIONS.md" in bundle

    operations = (ROOT / "docs/OPERATIONS.md").read_text(encoding="utf-8")
    assert "## Operator Install From Bundle" in operations, (
        "the bundle install steps must live in a document the bundle actually ships"
    )
    assert "## Operator Install From Bundle" not in (ROOT / "docs/RELEASE.md").read_text(encoding="utf-8"), (
        "they should not be in both places, or they will drift"
    )


@pytest.mark.parametrize(
    "needed",
    [
        "README.md",
        "LICENSE",
        "docs/GETTING_STARTED.md",
        "docs/OPERATIONS.md",
        "docs/OPERATOR_GUIDE.md",
        "docs/LOCAL_NODE_AGENT.md",
        "docker-compose.prod.yml",
        "docker-compose.ghcr.yml",
        ".env.production.example",
        "deploy/agent/install.sh",
        "scripts/check_setup.py",
        "config/vantage.bootstrap.toml",
    ],
)
def test_everything_an_operator_needs_ships(bundle: list[str], needed: str) -> None:
    assert needed in bundle


def test_security_transparency_still_ships(bundle: list[str]) -> None:
    """Process went; the security record stayed, deliberately.

    A project that publishes a threat model and an audit should not quietly
    drop them from the artifact people actually download.
    """
    for name in (
        "SECURITY.md",
        "docs/security/THREAT_MODEL.md",
        "docs/security/SECURITY_AUDIT.md",
        "docs/security/AGENT_AUTH.md",
        "docs/security/BASE_IMAGE_CVES.md",
        ".security/findings.json",
    ):
        assert name in bundle, f"{name} should still ship"


def test_no_real_configuration_ships(bundle: list[str]) -> None:
    """The bootstrap config is the example, renamed, never the live one."""
    assert "config/vantage.bootstrap.toml" in bundle
    assert ".env" not in bundle
    assert ".env.production" not in bundle


# --- the matcher itself ---------------------------------------------------


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("docs/OPERATIONS.md", True),
        ("docs/RELEASE.md", False),
        ("docs/releases/V1.0.0_RELEASE_NOTES.md", False),
        ("docs/releases/anything/at/all.md", False),
        ("docs/walkthrough/VIDEO_SCRIPT.md", False),
        ("docs/security/THREAT_MODEL.md", True),
        ("docs/security/MTLS_RESEARCH.md", False),
        # A prefix that only looks like a directory entry must not match.
        ("docs/RELEASE.md.bak", True),
        ("docs/releases-overview.md", True),
    ],
)
def test_the_matcher_distinguishes_directories_from_prefixes(path: str, expected: bool) -> None:
    assert is_for_operators(path) is expected


def test_the_lists_do_not_contradict_each_other() -> None:
    """An explicitly copied file is not subject to the docs exclusions."""
    contradictions = [name for name in FILES if not is_for_operators(name)]

    assert contradictions == [], f"these files are both copied and excluded: {contradictions}"
    assert ".github" not in TRACKED_PATHS, "repository machinery should not be collected at all"
