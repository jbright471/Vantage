"""The base images stay pinned, and stay patched.

ADR-002 records how the backend image went two months unpatched while three
mechanisms were supposed to be keeping it current. The one that failed most
quietly was an `apt-get install --only-upgrade` against a hand-written list of
package names: it was assembled for an earlier round of util-linux and OpenSSL
findings, and when the next CVEs landed in `apt`, `libzstd1` and `zlib1g` the
step kept succeeding and fixing nothing.

That is the failure mode worth pinning. A list of names is not wrong on the day
it is written; it decays, and nothing announces the decay. These tests say the
two halves of the decision out loud: pinned by digest, and upgraded without a
list.
"""

from __future__ import annotations

from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DOCKERFILES = ("Dockerfile.backend", "Dockerfile.backend.prod")

PINNED_BASE = re.compile(r"^FROM\s+\S+@sha256:[0-9a-f]{64}", re.MULTILINE)


def contents(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", BACKEND_DOCKERFILES)
def test_the_base_image_is_pinned_by_digest(name: str) -> None:
    """A bare tag would make the image for a released version change over time."""
    assert PINNED_BASE.search(contents(name)), f"{name} must pin its base image by digest"


@pytest.mark.parametrize("name", BACKEND_DOCKERFILES)
def test_the_upgrade_is_not_a_list_of_package_names(name: str) -> None:
    """The regression, stated as the flag that caused it.

    `--only-upgrade` with explicit packages covers the CVEs known when somebody
    last edited the line, and silently stops there.
    """
    assert "--only-upgrade" not in contents(name), (
        f"{name} upgrades named packages only; a new CVE in an unlisted package would be missed"
    )


@pytest.mark.parametrize("name", BACKEND_DOCKERFILES)
def test_security_fixes_are_applied_at_build_time(name: str) -> None:
    """The other half: pinning without upgrading ships known-fixed holes."""
    text = contents(name)

    assert "apt-get update" in text
    assert "apt-get upgrade" in text, f"{name} pins a base image but never applies fixes published since"


def test_the_two_backend_images_pin_the_same_base() -> None:
    """Drift here means development and production run different operating systems.

    Easy to introduce, because a Dependabot bump or a hand edit touches one file
    and the reviewer has no reason to look at the other.
    """
    digests = {}
    for name in BACKEND_DOCKERFILES:
        match = PINNED_BASE.search(contents(name))
        assert match, name
        digests[name] = match.group(0).split("@", 1)[1]

    assert len(set(digests.values())) == 1, f"the backend images pin different bases: {digests}"


def test_the_decision_record_is_accepted_and_linked() -> None:
    """The change and its reasoning travel together, or the next reader guesses."""
    adr = ROOT / "docs/architecture/ADR-002-base-image-patching.md"

    assert adr.is_file()
    assert "- Status: accepted" in adr.read_text(encoding="utf-8"), (
        "the Dockerfiles implement ADR-002, so it is no longer a proposal"
    )
    assert "ADR-002-base-image-patching.md" in (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")


TRIAGE = ROOT / "docs/security/BASE_IMAGE_CVES.md"


def test_the_remaining_findings_are_triaged() -> None:
    """A count with no triage tells a reader nothing about whether to worry."""
    assert TRIAGE.is_file(), "the base-image findings should be triaged somewhere a reader can find"


def test_the_triage_is_pinned_to_the_base_it_assessed() -> None:
    """The alarm on a hand-written CVE list.

    This document is exactly the thing ADR-002 warns about: names and numbers
    written down on one day, silently wrong later. The difference is that
    bumping the base now fails this test, so a bump has to either re-triage or
    deliberately re-pin. Without it the triage would decay the same way the
    `--only-upgrade` list did.
    """
    match = PINNED_BASE.search(contents("Dockerfile.backend.prod"))
    assert match
    digest = match.group(0).split("@", 1)[1]

    assert digest in TRIAGE.read_text(encoding="utf-8"), (
        f"the Dockerfiles pin {digest}, which the triage does not mention: "
        "re-triage against the new base, or re-pin the document to it"
    )


def test_the_triage_is_reachable_from_the_security_entry_points() -> None:
    """Unlinked security documentation is the same as absent."""
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    adr = (ROOT / "docs/architecture/ADR-002-base-image-patching.md").read_text(encoding="utf-8")

    assert "BASE_IMAGE_CVES.md" in security, "SECURITY.md should point at the triage"
    assert "BASE_IMAGE_CVES.md" in adr, "ADR-002 should point at the triage of what it leaves behind"


def test_security_md_does_not_still_promise_a_package_list() -> None:
    """SECURITY.md described the mechanism #63 removed.

    It told readers the build upgrades "the selected util-linux, PCRE2, and
    OpenSSL packages", which was the allowlist whose decay ADR-002 records. A
    posture document that describes a mechanism the repository no longer has is
    worse than one that says nothing.
    """
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")

    assert "selected util-linux, PCRE2, and OpenSSL packages" not in security
    assert "every security fix Debian has published" in security, (
        "SECURITY.md should describe the blanket upgrade the Dockerfiles actually run"
    )
