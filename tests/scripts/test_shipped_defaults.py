"""The defaults an operator gets before they configure anything.

A clean-machine rehearsal of the v1.0.0 bundle found the control plane polling
`127.0.0.1:11400` out of the box. Ollama listens on 11434, so a stock install
polled a port nothing was bound to, found no models, and reported the node's
Ollama status as `error` with nothing on screen explaining why. The port was a
router port specific to the machine Vantage grew up on, and it had been copied
into the code default, the bootstrap config, both env templates, all three
Compose files and the setup wizard.

Nothing failed, because every test supplied its own endpoints. These tests take
the opposite view: they read the files an operator actually receives and check
the defaults in them agree with each other and with Ollama.
"""

from __future__ import annotations

from pathlib import Path
import re
import tomllib

import pytest

ROOT = Path(__file__).resolve().parents[2]

# Ollama's own listening port. Not a preference -- it is the port the upstream
# project binds, so it is the only defensible default for a tool that claims to
# observe an existing Ollama install without being configured first.
OLLAMA_PORT = "11434"

ENDPOINT_ENV = "VANTAGE_LOCAL_OLLAMA_BASE_URLS"

ENV_TEMPLATES = (".env.example", ".env.production.example")
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.prod.yml", "docker-compose.ghcr.yml")
BOOTSTRAP_CONFIGS = ("config/vantage.bootstrap.example.toml", "config/vantage.bootstrap.toml")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_the_code_default_is_ollamas_own_port() -> None:
    from backend.app.services.endpoint_overrides import DEFAULT_LOCAL_OLLAMA_BASE_URLS

    shipped = DEFAULT_LOCAL_OLLAMA_BASE_URLS
    assert shipped == (f"http://127.0.0.1:{OLLAMA_PORT}",)


def test_the_bootstrap_config_default_is_ollamas_own_port() -> None:
    from backend.app.config import BootstrapConfig

    assert BootstrapConfig().local_ollama_base_urls == [f"http://127.0.0.1:{OLLAMA_PORT}"]


def test_there_is_exactly_one_default_endpoint() -> None:
    """Two defaults are worse than one wrong one.

    `collect_local_snapshot` sets the node's Ollama status to `error` if any
    configured endpoint fails, so shipping both a router port and Ollama's port
    guarantees a permanent error on every install where only one is bound.
    `docker-compose.ghcr.yml` shipped exactly that pair.
    """
    from backend.app.services.endpoint_overrides import DEFAULT_LOCAL_OLLAMA_BASE_URLS

    assert len(DEFAULT_LOCAL_OLLAMA_BASE_URLS) == 1

    for rel in COMPOSE_FILES:
        defaults = re.findall(rf"\$\{{{ENDPOINT_ENV}:-([^}}]+)\}}", read(rel))
        for default in defaults:
            assert "," not in default, f"{rel} ships more than one default endpoint: {default}"


@pytest.mark.parametrize("rel", BOOTSTRAP_CONFIGS)
def test_the_shipped_bootstrap_files_agree_with_the_code(rel: str) -> None:
    """The file an operator edits and the default they get must not drift apart."""
    from backend.app.services.endpoint_overrides import DEFAULT_LOCAL_OLLAMA_BASE_URLS

    with open(ROOT / rel, "rb") as handle:
        parsed = tomllib.load(handle)

    assert parsed["local_ollama_base_urls"] == list(DEFAULT_LOCAL_OLLAMA_BASE_URLS)


@pytest.mark.parametrize("rel", ENV_TEMPLATES)
def test_the_env_templates_point_at_ollamas_own_port(rel: str) -> None:
    values = re.findall(rf"^{ENDPOINT_ENV}=(.+)$", read(rel), flags=re.MULTILINE)

    assert values, f"{rel} no longer documents {ENDPOINT_ENV}"
    for value in values:
        assert f":{OLLAMA_PORT}" in value, f"{rel} suggests {value.strip()}"


@pytest.mark.parametrize("rel", COMPOSE_FILES)
def test_the_compose_defaults_point_at_ollamas_own_port(rel: str) -> None:
    text = read(rel)
    if ENDPOINT_ENV not in text:
        pytest.skip(f"{rel} does not set {ENDPOINT_ENV}")

    for line in text.splitlines():
        if ENDPOINT_ENV in line:
            assert f":{OLLAMA_PORT}" in line, f"{rel} sets {line.strip()}"


def test_the_remote_agent_also_defaults_to_ollamas_own_port() -> None:
    """The agent polls Ollama on the worker it runs on, so it has the same default.

    This one was already correct. It is pinned because the two halves drifting
    apart is how the control plane ended up on a different port in the first
    place.
    """
    from agent.app.collectors import DEFAULT_AGENT_OLLAMA_BASE_URLS

    shipped = DEFAULT_AGENT_OLLAMA_BASE_URLS
    assert shipped == (f"http://127.0.0.1:{OLLAMA_PORT}",)
