from datetime import UTC, datetime, timedelta
import json
import re

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import BootstrapConfig
from backend.app.models import Base, Node, RoutingRule, Run, WarningRecord
from backend.app.services.demo import collect_demo_snapshot, seed_demo_data
from backend.app.services.polling import classify_health, normalize_snapshot
from backend.app.services.state import build_full_state

# Anything that would reveal, or be mistaken for, somebody's actual network.
PRIVATE_ADDRESS = re.compile(r"\b(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)")


def build_session_factory():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def demo_config() -> BootstrapConfig:
    return BootstrapConfig(stale_after_seconds=30, unreachable_after_seconds=60)


def test_seed_demo_data_populates_safe_shareable_state() -> None:
    session_factory = build_session_factory()

    with session_factory() as session:
        seed_demo_data(session)
        state = build_full_state(session, config=demo_config())

    assert {node["node_id"] for node in state["nodes"]} >= {"demo-control", "demo-worker"}
    assert {run["run_id"] for run in state["runs"]} >= {
        "demo-run-capability-ok",
        "demo-run-routing-dry-run",
        "demo-run-eval-failed",
    }
    assert {model["model_name"] for model in state["models"]} >= {"llama3.1:8b", "qwen2.5-coder:14b"}
    assert any(rule["rule_id"] == "demo-interactive-local-first" for rule in state["routing"])

    serialized = json.dumps(state)
    assert not PRIVATE_ADDRESS.search(serialized), "demo state must not carry a private-range address"
    assert "C:\\Users" not in serialized


def test_demo_fleet_reads_as_nominal() -> None:
    """The first thing a newcomer sees must not look broken.

    This mirrors `summarizeAttention` in the frontend: stale nodes, degraded
    nodes, pending runs and active warnings all count as signals needing
    attention, and a demo that reports any of them reads as a fault rather than
    a feature.
    """
    session_factory = build_session_factory()

    with session_factory() as session:
        seed_demo_data(session)
        state = build_full_state(session, config=demo_config())

    enabled = [node for node in state["nodes"] if node["enabled"]]
    assert enabled, "the demo seeds at least one enabled node"
    assert [node for node in enabled if node["observed_status"] != "healthy"] == []
    assert [node for node in enabled if node["freshness"] != "live"] == []
    assert [run for run in state["runs"] if run["status"] in {"submitted_unverified", "running"}] == []
    assert state["warnings"] == []


def test_demo_warning_is_seeded_acknowledged_not_active() -> None:
    """The warning example is history, not an alarm — but it is still there."""
    session_factory = build_session_factory()

    with session_factory() as session:
        seed_demo_data(session)
        warning = session.get(WarningRecord, "demo-warning-worker-telemetry")

        assert warning is not None
        assert warning.status == "acknowledged"
        assert warning.severity == "info"


def test_demo_snapshot_keeps_a_node_healthy_and_live() -> None:
    """The reason polling no longer wrecks demo mode.

    `collect_demo_snapshot` stands in for the collectors, so the poll loop
    rewrites the seeded fleet with data that still classifies healthy and still
    carries a current `captured_at`.
    """
    node = Node(node_id="demo-worker", display_name="Demo Worker", base_url="http://192.0.2.20:9110", role="remote")
    before = datetime.now(UTC)

    snapshot = collect_demo_snapshot(node)

    assert snapshot["node_id"] == "demo-worker"
    assert snapshot["ollama_json"]["status"] == "ok"
    assert snapshot["ollama_json"]["errors"] == []
    assert classify_health(normalize_snapshot(snapshot)) == "healthy"
    assert before - timedelta(seconds=5) <= snapshot["captured_at"] <= datetime.now(UTC)
    assert not PRIVATE_ADDRESS.search(json.dumps(snapshot, default=str))


def test_demo_snapshot_values_move_but_stay_plausible() -> None:
    """A dashboard whose numbers never change does not look live."""
    node = Node(node_id="demo-control", display_name="Demo Control", base_url="http://127.0.0.1:8000", role="primary")
    base = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)

    samples = [collect_demo_snapshot(node, now=base + timedelta(seconds=offset)) for offset in range(0, 120, 10)]
    temperatures = {sample["gpu_json"][0]["temperature_c"] for sample in samples}

    assert len(temperatures) > 1, "GPU temperature should vary across the cycle"
    for sample in samples:
        gpu = sample["gpu_json"][0]
        assert 40 <= gpu["temperature_c"] <= 85
        assert 0 <= gpu["utilization_percent"] <= 100
        assert 0 < gpu["memory_used_mb"] <= gpu["memory_total_mb"]
        assert 0 <= sample["cpu_json"]["usage_percent"] <= 100


def test_demo_snapshot_is_stable_within_a_moment() -> None:
    """Derived from the clock, not `random`, so a test can pin it."""
    node = Node(node_id="demo-control", display_name="Demo Control", base_url="http://127.0.0.1:8000", role="primary")
    moment = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)

    assert collect_demo_snapshot(node, now=moment) == collect_demo_snapshot(node, now=moment)


def test_demo_nodes_do_not_move_in_lockstep() -> None:
    moment = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    control = Node(node_id="demo-control", display_name="C", base_url="http://127.0.0.1:8000", role="primary")
    worker = Node(node_id="demo-worker", display_name="W", base_url="http://192.0.2.20:9110", role="remote")

    control_cpu = collect_demo_snapshot(control, now=moment)["cpu_json"]["usage_percent"]
    worker_cpu = collect_demo_snapshot(worker, now=moment)["cpu_json"]["usage_percent"]

    assert control_cpu != worker_cpu


def test_seed_demo_data_is_idempotent() -> None:
    session_factory = build_session_factory()

    with session_factory() as session:
        seed_demo_data(session)
        seed_demo_data(session)

        demo_nodes = session.scalars(select(Node).where(Node.node_id.in_(["demo-control", "demo-worker"]))).all()
        demo_runs = session.scalars(select(Run).where(Run.run_id.like("demo-run-%"))).all()
        demo_rules = session.scalars(select(RoutingRule).where(RoutingRule.rule_id.like("demo-%"))).all()

    assert len(demo_nodes) == 2
    assert len(demo_runs) == 3
    assert len(demo_rules) == 2
