"""A release must not be publishable without its notes.

v1.0.0 published with an empty body. Everything else about that release was
right -- the tag, the checksummed bundle, both container images, the SBOMs --
and the public page was a bare title with two download links. No install
instructions, and no warning that the default Ollama endpoint had moved, which
is the one thing an upgrading operator needed to read.

The notes were written. `docs/releases/V1.0.0_RELEASE_NOTES.md` had been in the
tree for the whole rehearsal. `release.yml` simply never passed a body to the
release action, and nothing anywhere would have said so: the absence was only
visible by opening the finished page, and a published release page is not
somewhere anyone goes looking for something missing.

So these tests cover two different things, and the second set matters more:

- the resolver maps a version to its notes file and fails loudly without one
- `release.yml` actually uses it, and verifies the result before publishing

Only the second kind would have caught the original bug. A resolver nobody
wired in is exactly as quiet as a notes file nobody pasted.
"""

from __future__ import annotations

from pathlib import Path
import re

import pytest
import yaml

from scripts.resolve_release_notes import main, notes_filename, resolve

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/release.yml"
STAGED = "dist/releases/RELEASE_NOTES.md"

RELEASED_VERSION = re.compile(r"^## \[(\d+\.\d+\.\d+)\]")


def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def steps(job: str) -> list[dict]:
    return workflow()["jobs"][job]["steps"]


def newest_released_version() -> str:
    """The top numbered section of the changelog, skipping `[Unreleased]`."""
    for line in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines():
        match = RELEASED_VERSION.match(line)
        if match:
            return match.group(1)
    raise AssertionError("the changelog has no released version section")


# --- the resolver ---------------------------------------------------------


def test_the_tag_name_maps_to_the_notes_the_repository_already_has() -> None:
    assert resolve("v1.0.0") == ROOT / "docs/releases/V1.0.0_RELEASE_NOTES.md"


@pytest.mark.parametrize("version", ["v1.0.0", "V1.0.0", "1.0.0", " v1.0.0 "])
def test_the_leading_v_and_surrounding_space_are_optional(version: str) -> None:
    """The tag is `v1.0.0` and the file is `V1.0.0_...`; neither should be the caller's problem."""
    assert notes_filename(version) == "V1.0.0_RELEASE_NOTES.md"


def test_a_missing_notes_file_names_the_path_to_create(tmp_path: Path) -> None:
    """A failed release job should not make the reader deduce the filename."""
    with pytest.raises(FileNotFoundError) as caught:
        resolve("v9.9.9", root=tmp_path)

    assert "docs/releases/V9.9.9_RELEASE_NOTES.md" in str(caught.value)


def test_no_version_at_all_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no version given"):
        resolve("v", root=tmp_path)


@pytest.mark.parametrize("body", ["", "   \n\n  \t\n"])
def test_an_empty_notes_file_is_rejected(tmp_path: Path, body: str) -> None:
    """An empty file publishes the identical blank page, so it must fail the same way."""
    notes = tmp_path / "docs/releases/V2.0.0_RELEASE_NOTES.md"
    notes.parent.mkdir(parents=True)
    notes.write_text(body, encoding="utf-8")

    with pytest.raises(ValueError, match="empty"):
        resolve("v2.0.0", root=tmp_path)


def test_the_command_fails_and_says_so_on_the_job_summary(capsys: pytest.CaptureFixture) -> None:
    assert main(["--version", "v9.9.9"]) == 1
    assert "::error::" in capsys.readouterr().err


def test_the_command_stages_the_notes_for_the_publish_job(tmp_path: Path) -> None:
    destination = tmp_path / "dist/releases/RELEASE_NOTES.md"

    assert main(["--version", "v1.0.0", "--output", str(destination)]) == 0
    assert destination.read_text(encoding="utf-8") == (ROOT / "docs/releases/V1.0.0_RELEASE_NOTES.md").read_text(
        encoding="utf-8"
    )


# --- the workflow that has to use it -------------------------------------


def test_the_release_is_published_with_a_body() -> None:
    """The regression itself, stated as the one line that was missing."""
    publish = [step for step in steps("publish-release") if "action-gh-release" in str(step.get("uses", ""))]

    assert len(publish) == 1, "expected exactly one step that publishes the release"
    assert publish[0]["with"].get("body_path") == STAGED, (
        "the release action must be given a body, or the published page is a bare title"
    )


def test_the_notes_are_resolved_before_anything_is_published() -> None:
    """Position is the point.

    Resolving the notes inside `publish-release` would fail after the images
    were already pushed to a public registry, leaving a tag whose images exist
    and whose release does not. Doing it in `build-release` fails while
    everything is still private.
    """
    staging = [step for step in steps("build-release") if "resolve_release_notes.py" in str(step.get("run", ""))]
    assert len(staging) == 1, "build-release must resolve the notes"

    jobs = workflow()["jobs"]
    assert "build-release" in jobs["publish-images"]["needs"]
    assert "build-release" in jobs["publish-release"]["needs"]


def test_the_staged_notes_travel_with_the_bundle() -> None:
    """`publish-release` never checks the repository out, so the notes must be in the artifact."""
    upload = [step for step in steps("build-release") if "upload-artifact" in str(step.get("uses", ""))]

    assert len(upload) == 1
    assert STAGED in upload[0]["with"]["path"]


def test_the_publish_job_checks_the_notes_before_publishing() -> None:
    """Belt and braces: the build job proved they exist, this proves they arrived."""
    names = [str(step.get("name", "")) for step in steps("publish-release")]
    runs = [str(step.get("run", "")) for step in steps("publish-release")]

    guard = next((index for index, run in enumerate(runs) if STAGED in run and "-s " in run), None)
    assert guard is not None, "publish-release must verify the notes are present and non-empty"

    publish = next(
        index for index, step in enumerate(steps("publish-release")) if "action-gh-release" in str(step.get("uses", ""))
    )
    assert guard < publish, f"the check must run before the publish step, got {names}"


# --- the tie to the next release -----------------------------------------


def test_the_newest_changelog_version_has_notes() -> None:
    """The guard that makes this mandatory at test time rather than at tag time.

    Cutting a changelog section without writing its notes now fails in CI, long
    before anyone pushes a tag.
    """
    version = newest_released_version()

    assert resolve(version).is_file(), f"changelog has {version} but no release notes for it"
