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

from scripts.resolve_release_notes import absolutize_links, main, notes_filename, repository_path, resolve

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/release.yml"
STAGED = "dist/releases/RELEASE_NOTES.md"
REPO = "https://github.com/jbright471/Vantage"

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

    assert main(["--version", "v1.0.0", "--repo-url", REPO, "--output", str(destination)]) == 0

    staged = destination.read_text(encoding="utf-8")
    source = (ROOT / "docs/releases/V1.0.0_RELEASE_NOTES.md").read_text(encoding="utf-8")
    assert staged != source, "the staged copy is rewritten for the release page, not copied"
    # Everything that is not a link target is untouched.
    assert staged.splitlines()[0] == source.splitlines()[0]


def test_publishing_without_a_repository_url_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Staging unrewritten notes would publish the broken links silently."""
    monkeypatch.delenv("GITHUB_SERVER_URL", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)

    assert main(["--version", "v1.0.0", "--output", str(tmp_path / "notes.md")]) == 1


# --- the links, which do not survive the move to a release page ----------


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("../RELEASE.md", "docs/RELEASE.md"),
        ("./V1_INSTALL_REHEARSAL.md", "docs/releases/V1_INSTALL_REHEARSAL.md"),
        ("V1_INSTALL_REHEARSAL.md", "docs/releases/V1_INSTALL_REHEARSAL.md"),
        ("../../CHANGELOG.md", "CHANGELOG.md"),
        ("../../README.md", "README.md"),
    ],
)
def test_a_relative_target_resolves_from_the_repository_root(target: str, expected: str) -> None:
    assert repository_path(target).as_posix() == expected


def test_resolution_does_not_use_the_host_separator() -> None:
    """`os.path.normpath` would emit `docs\\RELEASE.md` on Windows.

    A backslash is not a path separator in a URL, so the pinned link would be
    broken on exactly the machine the release bundle is built on. The repository
    has already shipped one Windows-only path fault; this is the same shape.
    """
    assert "\\" not in repository_path("../RELEASE.md").as_posix()


def test_a_target_above_the_repository_is_rejected() -> None:
    with pytest.raises(ValueError, match="outside the repository"):
        repository_path("../../../etc/passwd")


def test_relative_links_become_ref_pinned_urls() -> None:
    """The finding, stated as the link it produced.

    GitHub resolves a relative link in a release body against
    `/<owner>/<repo>/blob/<tag>/`, so `../RELEASE.md` published as
    `/<owner>/<repo>/blob/RELEASE.md` -- no ref in it at all.
    """
    rewritten = absolutize_links("see [the guide](../RELEASE.md)", REPO, "v1.0.0")

    assert rewritten == f"see [the guide]({REPO}/blob/v1.0.0/docs/RELEASE.md)"


def test_an_anchor_is_carried_through() -> None:
    rewritten = absolutize_links("[bundle install](../RELEASE.md#operator-install)", REPO, "v1.0.0")

    assert rewritten.endswith("/blob/v1.0.0/docs/RELEASE.md#operator-install)")


def test_a_link_title_is_preserved() -> None:
    rewritten = absolutize_links('[guide](../RELEASE.md "The guide")', REPO, "v1.0.0")

    assert rewritten == f'[guide]({REPO}/blob/v1.0.0/docs/RELEASE.md "The guide")'


@pytest.mark.parametrize(
    "link",
    [
        "[docs](https://example.com/page)",
        "[mail](mailto:someone@example.com)",
        "[section](#upgrade-notes)",
        "[protocol relative](//example.com/x)",
    ],
)
def test_links_that_already_work_anywhere_are_left_alone(link: str) -> None:
    assert absolutize_links(link, REPO, "v1.0.0") == link


def test_a_link_to_a_file_that_does_not_exist_fails() -> None:
    """Pinning a link to a missing file would publish a confident 404."""
    with pytest.raises(ValueError, match="do not exist"):
        absolutize_links("[gone](../NOPE.md)", REPO, "v1.0.0")


def test_every_link_in_the_shipped_notes_is_rewritten_and_resolvable() -> None:
    """The whole v1.0.0 Links section broke this way, so check the real file.

    `absolutize_links` raising on a missing target means a clean return here is
    also the assertion that each rewritten path exists in the tree.
    """
    source = (ROOT / "docs/releases/V1.0.0_RELEASE_NOTES.md").read_text(encoding="utf-8")
    rewritten = absolutize_links(source, REPO, "v1.0.0")

    targets = re.findall(r"\]\(([^)\s]+)", rewritten)
    assert targets, "expected the notes to contain links"
    for target in targets:
        assert target.startswith(("http://", "https://", "#")), f"{target} would not resolve on a release page"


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
