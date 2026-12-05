"""What decides how the control plane authenticates to a remote agent.

`build_remote_agent_client` is six lines of precedence and every one of them is
a security decision: which environment variable holds the token, whether that
token travels as a bearer header or as an HMAC signature, and which key it is
signed with. None of it was covered.
"""

from backend.app.config import BootstrapConfig
from backend.app.models import Node
from backend.app.services.agent_transport import (
    AGENT_AUTH_MODE_ENV,
    AGENT_KEY_ID_ENV,
    build_remote_agent_client,
)

AGENT_URL = "http://192.0.2.30:9110"
DEFAULT_TOKEN_ENV = "VANTAGE_AGENT_SHARED_TOKEN"


def remote_node(**overrides) -> Node:
    fields = {
        "node_id": "remote-worker",
        "display_name": "Remote Worker",
        "base_url": AGENT_URL,
        "role": "remote",
    }
    fields.update(overrides)
    return Node(**fields)


def test_the_default_auth_mode_is_hmac_and_not_bearer(monkeypatch) -> None:
    """The one line here that must never be simplified away.

    `RemoteAgentClient` itself defaults to `bearer`, which puts the shared
    secret in a header on every single request. This function overrides that to
    `hmac`. Drop the `or "hmac"` as redundant and every node without an
    explicit mode starts sending its secret in clear text, with nothing failing
    and nothing logged.
    """
    monkeypatch.delenv(AGENT_AUTH_MODE_ENV, raising=False)

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.auth_mode == "hmac"


def test_a_node_chooses_its_own_auth_mode_over_the_environment(monkeypatch) -> None:
    """A fleet-wide default must not quietly downgrade one node's mode."""
    monkeypatch.setenv(AGENT_AUTH_MODE_ENV, "bearer")

    client = build_remote_agent_client(remote_node(auth_mode="hmac"), BootstrapConfig())

    assert client.auth_mode == "hmac"


def test_the_environment_sets_the_auth_mode_when_the_node_does_not(monkeypatch) -> None:
    monkeypatch.setenv(AGENT_AUTH_MODE_ENV, "bearer")

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.auth_mode == "bearer"


def test_the_token_is_read_from_the_environment_and_not_from_the_database(monkeypatch) -> None:
    """The node row names a variable; the value is fetched when the client is built.

    This is the reason a database dump does not hand over the fleet's
    credentials, so it is worth a test of its own rather than being implied by
    the others.
    """
    monkeypatch.setenv(DEFAULT_TOKEN_ENV, "shared-token-value")

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.auth_token == "shared-token-value"


def test_a_node_can_point_at_its_own_token_variable(monkeypatch) -> None:
    """Two agents, two secrets: rotating one leaves the other alone."""
    monkeypatch.setenv(DEFAULT_TOKEN_ENV, "fleet-wide-token")
    monkeypatch.setenv("VANTAGE_AGENT_TOKEN_WORKER_SEVEN", "worker-seven-token")

    client = build_remote_agent_client(
        remote_node(auth_config_json={"token_env": "VANTAGE_AGENT_TOKEN_WORKER_SEVEN"}),
        BootstrapConfig(),
    )

    assert client.auth_token == "worker-seven-token"


def test_the_configured_token_variable_name_is_honoured(monkeypatch) -> None:
    """`agent_auth_token_env` is a bootstrap setting, not a constant."""
    monkeypatch.setenv("VANTAGE_AGENT_TOKEN_FROM_BOOTSTRAP", "configured-token")

    config = BootstrapConfig(agent_auth_token_env="VANTAGE_AGENT_TOKEN_FROM_BOOTSTRAP")
    client = build_remote_agent_client(remote_node(), config)

    assert client.auth_token == "configured-token"


def test_a_missing_token_arrives_as_none_rather_than_an_empty_string(monkeypatch) -> None:
    """`RemoteAgentClient._headers` returns no headers at all for a falsey token.

    An empty string would take that same branch today, so this looks like a
    distinction without a difference. It is not: `None` says "this node has no
    credential configured", and `""` says "the credential is the empty string".
    Only the first is true, and only the first survives being passed on.
    """
    monkeypatch.delenv(DEFAULT_TOKEN_ENV, raising=False)

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.auth_token is None


def test_an_empty_token_variable_is_also_none(monkeypatch) -> None:
    monkeypatch.setenv(DEFAULT_TOKEN_ENV, "")

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.auth_token is None


def test_the_key_id_prefers_the_node_over_the_environment(monkeypatch) -> None:
    monkeypatch.setenv(AGENT_KEY_ID_ENV, "environment-key")

    client = build_remote_agent_client(
        remote_node(auth_config_json={"key_id": "node-key"}),
        BootstrapConfig(),
    )

    assert client.key_id == "node-key"


def test_the_environment_supplies_the_key_id_when_the_node_does_not(monkeypatch) -> None:
    monkeypatch.setenv(AGENT_KEY_ID_ENV, "environment-key")

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.key_id == "environment-key"


def test_no_key_id_anywhere_is_none_and_not_an_empty_string(monkeypatch) -> None:
    """An empty key id would be sent as a header the agent then has to look up.

    `RemoteAgentClient._headers` only adds `X-Vantage-Key-Id` when the key id is
    truthy, so `None` keeps the header off the wire entirely.
    """
    monkeypatch.delenv(AGENT_KEY_ID_ENV, raising=False)

    client = build_remote_agent_client(remote_node(), BootstrapConfig())

    assert client.key_id is None


def test_a_node_with_no_auth_config_at_all_still_builds(monkeypatch) -> None:
    """`auth_config_json` is nullable, and a bootstrap-seeded node leaves it null."""
    monkeypatch.setenv(DEFAULT_TOKEN_ENV, "shared-token-value")
    monkeypatch.delenv(AGENT_KEY_ID_ENV, raising=False)
    monkeypatch.delenv(AGENT_AUTH_MODE_ENV, raising=False)

    client = build_remote_agent_client(remote_node(auth_config_json=None), BootstrapConfig())

    assert client.base_url == AGENT_URL
    assert client.auth_token == "shared-token-value"
    assert client.auth_mode == "hmac"
    assert client.key_id is None
