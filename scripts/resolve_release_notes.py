"""Resolve the release notes for a version, and refuse to ship without them.

v1.0.0 published with an empty body. `release.yml` attached the bundle and the
checksums but never passed a body to the release action, so the public page was
a bare title and two file links: no install instructions, and no note that the
default Ollama endpoint had moved to 11434. The notes existed in
`docs/releases/V1.0.0_RELEASE_NOTES.md` the whole time, written for a paste
that nothing in the pipeline asked anyone to do.

Writing the notes was never the missing step. Noticing was: the only way to see
the gap was to open the finished page, and a release page is not somewhere
anyone looks for an absence. So the fix is not "remember to paste" -- it is to
make the pipeline resolve the notes itself and stop when it cannot.

This runs in the build job, before any image or release is published. A missing
or empty notes file fails the run while nothing has been made public yet.

It also rewrites the links. A release page is not served from the directory the
notes live in: GitHub resolves a relative link in a release body against
`/<owner>/<repo>/blob/<tag>/`, so `../RELEASE.md` becomes
`/<owner>/<repo>/blob/RELEASE.md`, which has no ref in it at all. Every one of
the nine links in the v1.0.0 notes broke that way on the published page while
being correct in the repository. The notes keep their repository-relative
links, which is what makes them readable in the tree and checkable by
`tests/scripts/test_doc_links.py`, and the published copy gets absolute
tag-pinned URLs instead.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path, PurePosixPath
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = PurePosixPath("docs/releases")

# `[text](target)` or `[text](target "title")`. Reference-style links and bare
# autolinks carry no relative target, so they are left alone by construction.
LINK = re.compile(r"(?P<prefix>\[[^\]]*\]\()(?P<target>[^)\s]+)(?P<title>\s+\"[^\"]*\")?(?P<suffix>\))")

# Anything already addressable from anywhere, plus in-page anchors.
ABSOLUTE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.IGNORECASE)


def normalize_version(version: str) -> str:
    """`v1.0.0`, `V1.0.0` and `1.0.0` all name the same release."""
    return version.strip().lstrip("vV")


def notes_filename(version: str) -> str:
    """The convention the repository already follows: `V1.0.0_RELEASE_NOTES.md`."""
    return f"V{normalize_version(version)}_RELEASE_NOTES.md"


def notes_path(version: str, root: Path = ROOT) -> Path:
    return root / NOTES_DIR / notes_filename(version)


def resolve(version: str, root: Path = ROOT) -> Path:
    """Return the notes file for `version`, or raise with what to do about it.

    The error names the exact path to create rather than the convention, so an
    operator reading a failed job does not have to work the filename out.
    """
    normalized = normalize_version(version)
    if not normalized:
        raise ValueError("no version given, so there is no release to find notes for")

    path = notes_path(version, root)
    if not path.is_file():
        relative = path.relative_to(root).as_posix()
        raise FileNotFoundError(
            f"no release notes for {version}: expected {relative}.\n"
            f"Write that file before tagging. A release published without notes is a bare\n"
            f"title and a download link, which is what happened to v1.0.0."
        )

    if not path.read_text(encoding="utf-8").strip():
        relative = path.relative_to(root).as_posix()
        raise ValueError(f"{relative} is empty, which publishes the same blank page as having no notes at all")

    return path


def repository_path(target: str) -> PurePosixPath:
    """Where `target`, written inside `docs/releases/`, points from the repository root.

    Resolved by hand rather than with `os.path.normpath`, which uses the host
    separator: on Windows it turns `docs/RELEASE.md` into `docs\\RELEASE.md`,
    and a backslash in a URL is not a path separator. The release bundle has
    already shipped one Windows-only path fault; this is the same shape.
    """
    parts: list[str] = []
    for part in (NOTES_DIR / target).parts:
        if part == ".":
            continue
        if part == "..":
            if not parts:
                raise ValueError(f"link {target!r} points outside the repository")
            parts.pop()
            continue
        parts.append(part)

    if not parts:
        raise ValueError(f"link {target!r} resolves to the repository root, not a file")
    return PurePosixPath(*parts)


def absolutize_links(text: str, repo_url: str, ref: str, root: Path = ROOT) -> str:
    """Rewrite repository-relative links to absolute, ref-pinned URLs.

    Pinned to the ref rather than to the default branch, so a link read in
    v1.0.0's notes keeps showing the file as v1.0.0 shipped it.

    A link whose target does not exist is an error. That is the same class of
    fault as the empty body: something a reader discovers and the pipeline
    does not.
    """
    broken: list[str] = []

    def rewrite(match: re.Match[str]) -> str:
        target = match.group("target")
        if ABSOLUTE.match(target):
            return match.group(0)

        path_part, _, anchor = target.partition("#")
        if not path_part:
            return match.group(0)

        resolved = repository_path(path_part)
        if not (root / resolved).exists():
            broken.append(f"{target} -> {resolved.as_posix()}")
            return match.group(0)

        url = f"{repo_url.rstrip('/')}/blob/{ref}/{resolved.as_posix()}"
        if anchor:
            url = f"{url}#{anchor}"
        return f"{match.group('prefix')}{url}{match.group('title') or ''}{match.group('suffix')}"

    rewritten = LINK.sub(rewrite, text)

    if broken:
        listed = "\n".join(f"  {entry}" for entry in broken)
        raise ValueError(f"the release notes link to files that do not exist:\n{listed}")

    return rewritten


def default_repo_url() -> str | None:
    server = os.environ.get("GITHUB_SERVER_URL")
    repository = os.environ.get("GITHUB_REPOSITORY")
    if server and repository:
        return f"{server.rstrip('/')}/{repository}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="the release version or tag, e.g. v1.0.0")
    parser.add_argument("--output", help="write the publishable notes here, for the publish job to read")
    parser.add_argument("--repo-url", default=default_repo_url(), help="e.g. https://github.com/owner/repo")
    parser.add_argument("--ref", help="the ref to pin links to; defaults to the version as given")
    args = parser.parse_args(argv)

    try:
        path = resolve(args.version)
    except (FileNotFoundError, ValueError) as exc:
        # `::error::` surfaces this on the workflow summary, not only in the log.
        print(f"::error::{exc}", file=sys.stderr)
        return 1

    print(f"release notes for {args.version}: {path.relative_to(ROOT).as_posix()}")

    if not args.output:
        return 0

    if not args.repo_url:
        print(
            "::error::--repo-url is required to publish notes (or GITHUB_SERVER_URL and "
            "GITHUB_REPOSITORY in the environment): the notes' relative links do not work "
            "on a release page and have to be rewritten.",
            file=sys.stderr,
        )
        return 1

    try:
        body = absolutize_links(path.read_text(encoding="utf-8"), args.repo_url, args.ref or args.version)
    except ValueError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1

    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(body, encoding="utf-8")
    print(
        f"staged at {destination.as_posix()} ({destination.stat().st_size} bytes), links pinned to {args.ref or args.version}"
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
