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
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = Path("docs/releases")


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="the release version or tag, e.g. v1.0.0")
    parser.add_argument("--output", help="copy the notes here, for the publish job to read")
    args = parser.parse_args(argv)

    try:
        path = resolve(args.version)
    except (FileNotFoundError, ValueError) as exc:
        # `::error::` surfaces this on the workflow summary, not only in the log.
        print(f"::error::{exc}", file=sys.stderr)
        return 1

    print(f"release notes for {args.version}: {path.relative_to(ROOT).as_posix()}")

    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        print(f"staged at {destination.as_posix()} ({destination.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
