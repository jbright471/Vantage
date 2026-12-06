"""Acceptance tests for what the console claims about a fleet.

Vantage's one promise is that configured, observed and derived state stay
visibly apart: a snapshot that has aged out must never pass itself off as
current, and a node that is merely quiet must never be reported as healthy.
These tests pin that promise at the seam where the UI's node rows are built.

Each case fixes `now` and the age of the last observation, then asserts on both
`freshness` and `observed_status` together -- asserting on either alone is what
would let the two silently merge.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import BootstrapConfig, BootstrapNode
from backend.app.models import Base, Node, NodeSnapshot
from backend.app.services.polling import classify_health
from backend.app.services.state import get_nodes_state

STALE_AFTER = 15
UNREACHABLE_AFTER = 30

NODE_ID = "worker-01"


def build_session_factory():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def config() -> BootstrapConfig:
    return BootstrapConfig(
        stale_after_seconds=STALE_AFTER,
        unreachable_after_seconds=UNREACHABLE_AFTER,
        nodes=[
            BootstrapNode(
                node_id=NODE_ID,
                display_name="Worker 01",
                base_url="http://192.0.2.20:9110",
                role="remote",
                enabled=True,
            )
        ],
    )


def ollama_ok() -> dict:
    return {"status": "ok", "models": [{"name": "llama3.1:8b", "digest": "sha256:aaa"}], "errors": []}


def ollama_failed() -> dict:
    return {"status": "error", "models": [], "errors": ["endpoint refused the connection"]}


def seed(session_factory, *, seen_seconds_ago: float | None, ollama: dict | None, health: str | None = None):
    """Create one node, optionally with one observation of a given age."""
    now = datetime.now(UTC)
    with session_factory() as session:
        session.add(
            Node(
                node_id=NODE_ID,
                display_name="Worker 01",
                base_url="http://192.0.2.20:9110",
                role="remote",
                enabled=True,
                created_from="bootstrap",
                last_seen_at=None if seen_seconds_ago is None else now - timedelta(seconds=seen_seconds_ago),
            )
        )
        if ollama is not None:
            captured_at = now - timedelta(seconds=seen_seconds_ago or 0)
            session.add(
                NodeSnapshot(
                    node_id=NODE_ID,
                    captured_at=captured_at,
                    gpu_json=[{"name": "GPU 0", "utilization_percent": 41, "memory_used_mb": 7000}],
                    cpu_json={"usage_percent": 12},
                    memory_json={"used_mb": 8192},
                    ollama_json=ollama,
                    health_status=health or classify_health({"ollama_json": ollama}),
                )
            )
        session.commit()
    with session_factory() as session:
        return get_nodes_state(session, config())[0]


# --- the seven states --------------------------------------------------------


def test_healthy_node_is_live_and_healthy() -> None:
    row = seed(build_session_factory(), seen_seconds_ago=1, ollama=ollama_ok())

    assert row["freshness"] == "live"
    assert row["observed_status"] == "healthy"
    assert row["model_count"] == 1
    assert row["ollama_errors"] == []


def test_degraded_node_is_live_and_degraded() -> None:
    """A node answering promptly with a broken runtime is current, not healthy."""
    row = seed(build_session_factory(), seen_seconds_ago=1, ollama=ollama_failed())

    assert row["freshness"] == "live"
    assert row["observed_status"] == "degraded"
    assert row["ollama_errors"] == ["endpoint refused the connection"]


def test_stale_node_keeps_its_last_known_health_but_is_marked_stale() -> None:
    """The evidence is old. It is still shown, and it is labelled as old."""
    row = seed(build_session_factory(), seen_seconds_ago=STALE_AFTER + 1, ollama=ollama_ok())

    assert row["freshness"] == "stale"
    # Still reported as healthy, because that is genuinely what was last seen.
    assert row["observed_status"] == "healthy"
    # And the caller can tell how old that is, rather than having to guess.
    assert row["last_seen_at"] is not None


def test_unreachable_node_stops_claiming_a_health_status() -> None:
    """Past the unreachable threshold the last reading is no longer evidence."""
    row = seed(build_session_factory(), seen_seconds_ago=UNREACHABLE_AFTER + 1, ollama=ollama_ok())

    assert row["freshness"] == "stale"
    assert row["observed_status"] == "unreachable"


def test_a_node_that_has_never_answered_is_unreachable_not_healthy() -> None:
    """A fresh install must not open on a fleet that looks fine."""
    row = seed(build_session_factory(), seen_seconds_ago=None, ollama=None)

    assert row["freshness"] == "stale"
    assert row["observed_status"] == "unreachable"
    assert row["last_seen_at"] is None
    assert row["model_count"] == 0
    assert row["gpu_stats"] == []
    assert row["cpu_usage_percent"] is None
    assert row["ollama_status"] is None


def test_reconnecting_node_returns_to_live_on_the_next_observation() -> None:
    """Recovery is driven by new evidence, not by clearing a flag."""
    session_factory = build_session_factory()
    row = seed(session_factory, seen_seconds_ago=UNREACHABLE_AFTER + 1, ollama=ollama_ok())
    assert row["observed_status"] == "unreachable"

    now = datetime.now(UTC)
    with session_factory() as session:
        node = session.get(Node, NODE_ID)
        node.last_seen_at = now
        session.add(
            NodeSnapshot(
                node_id=NODE_ID,
                captured_at=now,
                gpu_json=[],
                cpu_json={"usage_percent": 5},
                memory_json={"used_mb": 2048},
                ollama_json=ollama_ok(),
                health_status="healthy",
            )
        )
        session.commit()

    with session_factory() as session:
        recovered = get_nodes_state(session, config())[0]

    assert recovered["freshness"] == "live"
    assert recovered["observed_status"] == "healthy"


def test_partial_collector_failure_degrades_without_discarding_what_did_arrive() -> None:
    """One collector failing must not blank the telemetry the others returned."""
    row = seed(build_session_factory(), seen_seconds_ago=1, ollama=ollama_failed())

    assert row["observed_status"] == "degraded"
    # The host answered about itself even though its runtime did not.
    assert row["cpu_usage_percent"] == 12
    assert row["memory_used_mb"] == 8192
    assert row["gpu_stats"][0]["utilization_percent"] == 41
    # And the reason is carried through rather than reduced to a status word.
    assert row["ollama_errors"] == ["endpoint refused the connection"]


# --- the boundaries themselves ----------------------------------------------


@pytest.mark.parametrize(
    ("age", "expected_freshness"),
    [
        (STALE_AFTER - 1, "live"),
        (STALE_AFTER, "stale"),
        (STALE_AFTER + 1, "stale"),
    ],
)
def test_staleness_boundary_is_inclusive(age: int, expected_freshness: str) -> None:
    row = seed(build_session_factory(), seen_seconds_ago=age, ollama=ollama_ok())
    assert row["freshness"] == expected_freshness


@pytest.mark.parametrize(
    ("age", "expected_status"),
    [
        (UNREACHABLE_AFTER - 1, "healthy"),
        (UNREACHABLE_AFTER, "unreachable"),
        (UNREACHABLE_AFTER + 1, "unreachable"),
    ],
)
def test_unreachable_boundary_is_inclusive(age: int, expected_status: str) -> None:
    row = seed(build_session_factory(), seen_seconds_ago=age, ollama=ollama_ok())
    assert row["observed_status"] == expected_status


def test_freshness_and_health_are_never_collapsed_into_one_signal() -> None:
    """The combination that would prove the two had merged: stale yet healthy.

    If this ever fails, the console is capable of showing an old reading as a
    current one, which is the single failure mode Vantage exists to prevent.
    """
    row = seed(build_session_factory(), seen_seconds_ago=STALE_AFTER + 1, ollama=ollama_ok())

    assert (row["freshness"], row["observed_status"]) == ("stale", "healthy")
    assert row["freshness"] != row["observed_status"]
