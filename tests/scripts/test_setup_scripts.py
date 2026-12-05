"""Tests for the operator scripts in scripts/.

These scripts are what a stranger runs before anything else works, and they are
loaded by path rather than imported as a package so they keep working when
someone copies a single file out of a release bundle.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
from pathlib import Path
import secrets
import subprocess
import sys
from types import ModuleType
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


check_setup = load("check_setup")
rotate_agent_token = load("rotate_agent_token")
rotate_control_plane_secrets = load("rotate_control_plane_secrets")
build_release = load("build_release")


# --- dotenv parsing ----------------------------------------------------------


def test_env_file_parsing_handles_comments_quotes_and_padding(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "\n".join(
            [
                "# a comment",
                "",
                "   ",
                'QUOTED="quoted value"',
                "SINGLE='single value'",
                "  PADDED = spaced  ",
                "URL=https://example.invalid/path?a=b",
                "no_equals_here",
                "1BAD=skipped",
                "BAD-NAME=skipped",
            ]
        ),
        encoding="utf-8",
    )

    values = check_setup.read_env_file(env)

    assert values["QUOTED"] == "quoted value"
    assert values["SINGLE"] == "single value"
    assert values["PADDED"] == "spaced"
    # A value containing '=' must survive intact, or a webhook URL with a query
    # string silently becomes a different URL.
    assert values["URL"] == "https://example.invalid/path?a=b"
    assert "no_equals_here" not in values
    assert "1BAD" not in values
    assert "BAD-NAME" not in values


def test_env_file_parsing_tolerates_a_missing_file(tmp_path: Path) -> None:
    assert check_setup.read_env_file(tmp_path / "absent") == {}


# --- secret grading ----------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "missing_is_fatal", "weak_is_fatal", "expected"),
    [
        ("", True, True, "fail"),
        ("", False, False, "warn"),
        ("short", True, True, "fail"),
        ("short", True, False, "warn"),
        (f"{check_setup.PLACEHOLDER_PREFIX}-padded-out-to-be-long-enough", True, True, "fail"),
        ("x" * 40, True, True, "ok"),
    ],
)
def test_secret_grading(value: str, missing_is_fatal: bool, weak_is_fatal: bool, expected: str) -> None:
    report = check_setup.Report()
    check_setup.check_secret(
        report,
        "SOME_SECRET",
        "Some secret",
        value,
        missing_is_fatal=missing_is_fatal,
        weak_is_fatal=weak_is_fatal,
    )
    if expected == "fail":
        assert report.failures and not report.warnings
    elif expected == "warn":
        assert report.warnings and not report.failures
    else:
        assert not report.failures and not report.warnings


def test_a_long_placeholder_is_still_rejected() -> None:
    """Length alone must not launder a placeholder into an accepted secret."""
    report = check_setup.Report()
    check_setup.check_secret(
        report,
        "VANTAGE_CONTROL_PLANE_TOKEN",
        "Control-plane token",
        check_setup.PLACEHOLDER_VALUE,
        missing_is_fatal=True,
        weak_is_fatal=True,
    )
    assert len(check_setup.PLACEHOLDER_VALUE) >= check_setup.MIN_SECRET_LENGTH
    assert report.failures


# --- remote-agent HMAC -------------------------------------------------------


def test_hmac_matches_the_agent_implementation() -> None:
    """scripts/check_setup.py copies the signing scheme from agent/app/auth.py.

    If the agent's canonical message ever changes, this fails here rather than
    in an operator's terminal with an unexplained 401.
    """
    from agent.app import auth

    body = b'{"probe": true}'
    mine = check_setup.canonical_message(
        "get", "/health", "1700000000", "nonce-value", hashlib.sha256(body).hexdigest()
    )
    assert mine == auth.signature_message("get", "/health", "1700000000", "nonce-value", body)


def test_hmac_headers_verify_against_the_agent_signer() -> None:
    from agent.app import auth

    key = secrets.token_urlsafe(32)
    headers = check_setup.agent_hmac_headers("GET", "/health", key, key_id="worker-01")

    expected = auth.sign_request_message(
        key,
        auth.signature_message("GET", "/health", headers["X-Vantage-Timestamp"], headers["X-Vantage-Nonce"], b""),
    )
    assert headers["X-Vantage-Signature"] == expected
    assert headers["X-Vantage-Key-Id"] == "worker-01"
    assert "=" not in headers["X-Vantage-Nonce"]


def test_hmac_omits_the_key_id_header_when_unset() -> None:
    headers = check_setup.agent_hmac_headers("GET", "/health", "key")
    assert "X-Vantage-Key-Id" not in headers


# --- env-file rotation -------------------------------------------------------


@pytest.mark.parametrize("module", [rotate_agent_token, rotate_control_plane_secrets])
def test_upsert_replaces_in_place_and_preserves_neighbours(module: ModuleType) -> None:
    lines = ["FIRST=1", "TARGET=old", "LAST=2"]
    assert module.upsert(lines, "TARGET", "new") == ["FIRST=1", "TARGET=new", "LAST=2"]


@pytest.mark.parametrize("module", [rotate_agent_token, rotate_control_plane_secrets])
def test_upsert_appends_when_absent(module: ModuleType) -> None:
    assert module.upsert(["FIRST=1"], "TARGET", "new") == ["FIRST=1", "TARGET=new"]


@pytest.mark.parametrize("module", [rotate_agent_token, rotate_control_plane_secrets])
def test_upsert_does_not_match_a_name_that_merely_starts_the_same(module: ModuleType) -> None:
    lines = ["TARGET_SUFFIX=keep"]
    assert module.upsert(lines, "TARGET", "new") == ["TARGET_SUFFIX=keep", "TARGET=new"]


@pytest.mark.parametrize("module", [rotate_agent_token, rotate_control_plane_secrets])
def test_upsert_leaves_no_stale_duplicate_behind(module: ModuleType) -> None:
    """Rotation must revoke the old value, not just shadow it.

    Compose and read_env_file both take the LAST assignment, so replacing only
    the first would report success while the deployment kept the old secret.
    """
    lines = ["TARGET=old", "MIDDLE=1", "TARGET=also-old"]
    assert module.upsert(lines, "TARGET", "new") == ["TARGET=new", "MIDDLE=1"]


@pytest.mark.parametrize("module", [rotate_agent_token, rotate_control_plane_secrets])
def test_upsert_treats_the_value_literally(module: ModuleType) -> None:
    """A '$1' in a value must survive; the PowerShell original used -replace."""
    assert module.upsert(["TARGET=old"], "TARGET", "a$1b$&c") == ["TARGET=a$1b$&c"]


def test_agent_token_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    env = tmp_path / ".env.production"
    assert rotate_agent_token.main(["--env-file", str(env)]) == 0
    assert not env.exists()
    assert "Dry run only" in capsys.readouterr().out


def test_agent_token_apply_rewrites_only_the_token(tmp_path: Path) -> None:
    env = tmp_path / ".env.production"
    env.write_text("KEEP=1\nVANTAGE_AGENT_SHARED_TOKEN=old\nALSO_KEEP=2\n", encoding="utf-8")

    assert rotate_agent_token.main(["--env-file", str(env), "--apply"]) == 0

    lines = env.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "KEEP=1"
    assert lines[2] == "ALSO_KEEP=2"
    assert lines[1].startswith("VANTAGE_AGENT_SHARED_TOKEN=")
    assert lines[1] != "VANTAGE_AGENT_SHARED_TOKEN=old"


def test_secrets_are_not_printed_unless_asked(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    env = tmp_path / ".env"
    rotate_control_plane_secrets.main(["--env-file", str(env), "--apply"])
    out = capsys.readouterr().out

    assert "were not printed" in out
    written = env.read_text(encoding="utf-8")
    for line in written.splitlines():
        _, _, value = line.partition("=")
        assert value not in out


def test_agent_shared_token_only_leaves_the_operator_token_alone(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("VANTAGE_CONTROL_PLANE_TOKEN=keep-this-exact-value\n", encoding="utf-8")

    rotate_control_plane_secrets.main(["--env-file", str(env), "--apply", "--agent-shared-token-only"])

    written = env.read_text(encoding="utf-8")
    assert "VANTAGE_CONTROL_PLANE_TOKEN=keep-this-exact-value" in written
    assert "VANTAGE_AGENT_SHARED_TOKEN=" in written


def test_rotating_a_file_with_duplicates_actually_revokes_the_old_secret(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "\n".join(
            [
                "VANTAGE_CONTROL_PLANE_TOKEN=stale-first",
                "KEEP=1",
                "VANTAGE_CONTROL_PLANE_TOKEN=stale-last",
                "",
            ]
        ),
        encoding="utf-8",
    )

    rotate_control_plane_secrets.main(["--env-file", str(env), "--apply"])

    written = env.read_text(encoding="utf-8")
    assert "stale-first" not in written
    assert "stale-last" not in written
    assert written.count("VANTAGE_CONTROL_PLANE_TOKEN=") == 1
    assert "KEEP=1" in written
    # The effective value, as every reader resolves it, is the new one.
    assert len(check_setup.read_env_file(env)["VANTAGE_CONTROL_PLANE_TOKEN"]) >= check_setup.MIN_SECRET_LENGTH


def test_rotation_generates_distinct_operator_and_session_values(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    rotate_control_plane_secrets.main(["--env-file", str(env), "--apply"])

    values = check_setup.read_env_file(env)
    assert values["VANTAGE_CONTROL_PLANE_TOKEN"] != values["VANTAGE_SESSION_SIGNING_KEY"]
    assert len(values["VANTAGE_CONTROL_PLANE_TOKEN"]) >= check_setup.MIN_SECRET_LENGTH


# --- release bundle ----------------------------------------------------------


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="release bundles are built from tracked files")
def test_release_bundle_ships_docs_and_no_untracked_secrets(tmp_path: Path) -> None:
    output = tmp_path / "releases"
    assert build_release.main(["--version", "v0.0.0-test", "--output-dir", str(output)]) == 0

    archive = output / "vantage-v0.0.0-test.zip"
    names = set(zipfile.ZipFile(archive).namelist())

    assert "README.md" in names
    assert "RELEASE_NOTES.md" in names
    assert "docker-compose.ghcr.yml" in names
    assert "scripts/check_setup.py" in names
    # The bundle is published. An operator's live env file must never be in it.
    assert ".env" not in names
    assert not any(name.endswith("/.env") or name == ".env.production" for name in names)

    digest, _, filename = (output / "SHA256SUMS.txt").read_text(encoding="ascii").strip().partition("  ")
    assert filename == archive.name
    assert digest == hashlib.sha256(archive.read_bytes()).hexdigest()


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="release bundles are built from tracked files")
def test_release_bundle_carries_the_example_bootstrap_config(tmp_path: Path) -> None:
    output = tmp_path / "releases"
    build_release.main(["--version", "v0.0.0-test", "--output-dir", str(output)])

    with zipfile.ZipFile(output / "vantage-v0.0.0-test.zip") as archive:
        shipped = archive.read("config/vantage.bootstrap.toml").decode("utf-8")

    expected = (ROOT / "config" / "vantage.bootstrap.example.toml").read_bytes().decode("utf-8")
    # Compared verbatim, line endings included: the bundle is a byte-for-byte
    # copy, and a checkout on Windows may hold CRLF.
    assert shipped == expected


# --- the PowerShell wrappers stay thin ---------------------------------------


@pytest.mark.parametrize(
    ("wrapper", "target"),
    [
        ("check-setup.ps1", "check_setup.py"),
        ("build-release.ps1", "build_release.py"),
        ("rotate-agent-token.ps1", "rotate_agent_token.py"),
        ("rotate-control-plane-secrets.ps1", "rotate_control_plane_secrets.py"),
    ],
)
def test_powershell_wrappers_delegate_to_python(wrapper: str, target: str) -> None:
    text = (ROOT / "scripts" / wrapper).read_text(encoding="utf-8")
    assert target in text
    assert "python @arguments" in text
    assert "exit $LASTEXITCODE" in text


def test_every_python_script_runs_its_own_help() -> None:
    """--help is the cheapest proof that a script imports and parses on this OS."""
    for name in ("check_setup", "build_release", "rotate_agent_token", "rotate_control_plane_secrets"):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / f"{name}.py"), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"{name} --help failed: {result.stderr}"
        assert "usage:" in result.stdout


# --- host compatibility ------------------------------------------------------


OPERATOR_SCRIPTS = ["check_setup", "build_release", "rotate_agent_token", "rotate_control_plane_secrets"]


@pytest.mark.parametrize("name", OPERATOR_SCRIPTS)
def test_operator_scripts_parse_on_the_oldest_supported_python(name: str) -> None:
    """These run on the operator's host, not in the pinned container.

    The project targets 3.14 and ruff's formatter will happily emit 3.14-only
    syntax, which is a SyntaxError on the Python a Debian or Ubuntu box ships.
    An operator cannot verify a deployment with a script that will not parse.
    """
    source = (ROOT / "scripts" / f"{name}.py").read_text(encoding="utf-8")
    ast.parse(source, feature_version=(3, 11))


# --- secrets stay out of the report ------------------------------------------


def test_compose_check_masks_secrets_before_calling_docker(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Compose errors are quoted into the report, so Compose must not see secrets."""
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("services: {}\n", encoding="utf-8")

    monkeypatch.setenv("VANTAGE_CONTROL_PLANE_TOKEN", "live-operator-token-must-not-escape")
    monkeypatch.setenv("MY_API_KEY", "live-key-must-not-escape")
    monkeypatch.setenv("VANTAGE_BIND_ADDRESS", "127.0.0.1")
    monkeypatch.setattr(check_setup.shutil, "which", lambda _: "/usr/bin/docker")

    seen: dict[str, str] = {}

    def fake_run(*_args: object, env: dict[str, str] | None = None, **_kwargs: object) -> object:
        seen.update(env or {})
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(check_setup.subprocess, "run", fake_run)
    check_setup.check_compose(check_setup.Report(), compose, ["VANTAGE_CONTROL_PLANE_TOKEN"])

    assert "live-operator-token-must-not-escape" not in seen.values()
    assert "live-key-must-not-escape" not in seen.values()
    assert seen["VANTAGE_CONTROL_PLANE_TOKEN"] == check_setup.PLACEHOLDER_VALUE
    assert seen["MY_API_KEY"] == check_setup.PLACEHOLDER_VALUE
    # Non-secret variables are passed through, or Compose cannot resolve them.
    assert seen["VANTAGE_BIND_ADDRESS"] == "127.0.0.1"


def test_auth_mode_report_never_echoes_the_configured_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A value read from the secrets file must not be printed back verbatim."""
    env = tmp_path / ".env"
    env.write_text("VANTAGE_AGENT_AUTH_MODE=not-a-mode-but-looks-like-a-secret\n", encoding="utf-8")
    monkeypatch.setattr(check_setup.shutil, "which", lambda _: None)

    check_setup.main(["--env-file", str(env), "--control-plane-url", "http://127.0.0.1:1"])

    out = capsys.readouterr().out
    assert "not-a-mode-but-looks-like-a-secret" not in out
    assert "bearer, bearer_or_hmac, hmac" in out
