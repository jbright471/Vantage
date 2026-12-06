"""The shell a code fence claims must be the shell its commands run in.

A fence labelled `bash` that holds PowerShell is worse than no example: the
reader pastes it, the line fails, and they carry on with the rest of the block
believing it worked. That is how a recording guide ends up capturing a real
fleet because `VANTAGE_DEMO_MODE` was never set.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]

FENCE = re.compile(r"```(?P<shell>bash|sh|powershell|pwsh)\n(?P<body>.*?)```", re.S)

# Cmdlets and syntax that only PowerShell understands.
POWERSHELL_ONLY = re.compile(
    r"""(?x)
    \$\w+\s*=               # $variable assignment
    | \$env:                # environment scope
    | \b(Get|Set|Add|New|Remove|Copy|Move|Test|Write|Select|Where|ForEach
        |Push|Pop|Out|Join|Invoke|Start|Stop|Import|Export)-[A-Z]\w+
    | \s-replace\s
    | \|\s*Out-Null
    """
)

# POSIX syntax PowerShell would not run.
POSIX_ONLY = re.compile(
    r"""(?x)
    ^\s*(cp|mv|rm|mkdir|chmod|chown|sed|awk|grep|cat|export|sudo|printf)\s
    | \$\(date\s
    | \s>>\s
    | \|\s*(xclip|pbcopy|cut|tr)\b
    """,
    re.M,
)


def markdown_files() -> list[Path]:
    listing = subprocess.run(
        ["git", "ls-files", "*.md"], capture_output=True, text=True, check=True, cwd=ROOT
    ).stdout.split()
    return [ROOT / name for name in listing]


def fences(path: Path) -> list[tuple[int, str, str]]:
    text = path.read_text(encoding="utf-8")
    found = []
    for match in FENCE.finditer(text):
        line_number = text[: match.start()].count("\n") + 1
        found.append((line_number, match.group("shell"), match.group("body")))
    return found


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the checkout to list tracked docs")
def test_no_posix_fence_contains_powershell() -> None:
    offenders = []
    for path in markdown_files():
        for line_number, shell, body in fences(path):
            if shell not in {"bash", "sh"}:
                continue
            for offset, line in enumerate(body.splitlines(), start=1):
                # A trailing "# PowerShell: ..." note is the documented
                # equivalent, not a command the reader is meant to run.
                command = line.split("  # PowerShell:")[0]
                if POWERSHELL_ONLY.search(command):
                    offenders.append(f"{path.relative_to(ROOT)}:{line_number + offset}: {line.strip()}")
    assert not offenders, "PowerShell inside a bash fence:\n" + "\n".join(offenders)


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the checkout to list tracked docs")
def test_no_powershell_fence_contains_posix_only_syntax() -> None:
    offenders = []
    for path in markdown_files():
        for line_number, shell, body in fences(path):
            if shell not in {"powershell", "pwsh"}:
                continue
            for offset, line in enumerate(body.splitlines(), start=1):
                if POSIX_ONLY.search(line):
                    offenders.append(f"{path.relative_to(ROOT)}:{line_number + offset}: {line.strip()}")
    assert not offenders, "POSIX-only syntax inside a powershell fence:\n" + "\n".join(offenders)
