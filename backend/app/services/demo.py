"""Demo mode: a synthetic fleet, so a first run shows what Vantage is for.

Demo mode seeds two nodes and then *supplies their telemetry*. It does not stop
the poll loop. That matters: node freshness is derived from `last_seen_at`, so a
fleet that is seeded once and then left alone turns stale within
`stale_after_seconds` and unreachable soon after. The demo would rot while the
visitor watched it.

Instead `collect_demo_snapshot` stands in for the collectors, and everything
downstream -- normalisation, health classification, model placement, warnings,
the SSE broadcast -- runs exactly as it does against real hardware. The only
synthetic thing is the observation itself, which keeps demo mode honest about
the architecture it is demonstrating.
"""

from datetime import UTC, datetime, timedelta
import hashlib
import math
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import (
    EvalCase,
    EvalSchedule,
    EvalSuite,
    ModelPlacement,
    Node,
    NodeSnapshot,
    RoutingRule,
    RoutingRuleNode,
    Run,
    WarningRecord,
)


def demo_mode_enabled() -> bool:
    return os.getenv("VANTAGE_DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def seed_demo_data(session: Session) -> None:
    now = datetime.now(UTC)
    _seed_demo_nodes(session, now)
    _seed_demo_models(session, now)
    _seed_demo_routing(session)
    _seed_demo_runs(session, now)
    _seed_demo_eval_suite(session, now)
    _seed_demo_warning(session, now)
    session.commit()


def _seed_demo_nodes(session: Session, now: datetime) -> None:
    demo_nodes = [
        {
            "node_id": "demo-control",
            "display_name": "Demo Control",
            "base_url": "http://127.0.0.1:8000",
            "role": "primary",
            "health_status": "healthy",
            "captured_at": now,
            "gpu_json": [{"name": "NVIDIA RTX 5090", "memory_total_mb": 32768, "temperature_c": 54}],
            "cpu_json": {"usage_percent": 18},
            "memory_json": {"used_mb": 18432},
            "ollama_json": {
                "status": "ok",
                "models": [
                    {"name": "llama3.1:8b", "digest": "sha256:demo111"},
                    {"name": "qwen2.5-coder:14b", "digest": "sha256:demo222"},
                ],
                "errors": [],
            },
        },
        {
            "node_id": "demo-worker",
            "display_name": "Demo Worker",
            # RFC 5737 documentation range: never routable, and never somebody's host.
            "base_url": "http://192.0.2.20:9110",
            "role": "remote",
            "health_status": "healthy",
            "captured_at": now - timedelta(seconds=8),
            "gpu_json": [{"name": "NVIDIA RTX 3090", "memory_total_mb": 24576, "temperature_c": 62}],
            "cpu_json": {"usage_percent": 41},
            "memory_json": {"used_mb": 28672},
            "ollama_json": {
                "status": "ok",
                "models": [{"name": "llama3.1:8b", "digest": "sha256:demo111"}],
                "errors": [],
            },
        },
    ]

    for demo_node in demo_nodes:
        node = session.get(Node, demo_node["node_id"])
        if node is None:
            node = Node(
                node_id=demo_node["node_id"],
                display_name=demo_node["display_name"],
                base_url=demo_node["base_url"],
                role=demo_node["role"],
                enabled=True,
                created_from="demo",
            )
            session.add(node)
        node.last_seen_at = demo_node["captured_at"]
        snapshot = session.scalar(
            select(NodeSnapshot)
            .where(NodeSnapshot.node_id == demo_node["node_id"])
            .order_by(NodeSnapshot.captured_at.desc())
            .limit(1)
        )
        if snapshot is None:
            snapshot = NodeSnapshot(node_id=demo_node["node_id"], captured_at=demo_node["captured_at"])
            session.add(snapshot)
        snapshot.captured_at = demo_node["captured_at"]
        snapshot.gpu_json = demo_node["gpu_json"]
        snapshot.cpu_json = demo_node["cpu_json"]
        snapshot.memory_json = demo_node["memory_json"]
        snapshot.ollama_json = demo_node["ollama_json"]
        snapshot.health_status = demo_node["health_status"]


def _seed_demo_models(session: Session, now: datetime) -> None:
    placements = [
        ("demo-control", "llama3.1:8b", "sha256:demo111"),
        ("demo-worker", "llama3.1:8b", "sha256:demo111"),
        ("demo-control", "qwen2.5-coder:14b", "sha256:demo222"),
    ]
    for node_id, model_name, model_digest in placements:
        exists = session.scalar(
            select(ModelPlacement).where(
                ModelPlacement.node_id == node_id,
                ModelPlacement.model_name == model_name,
                ModelPlacement.model_digest == model_digest,
            )
        )
        if exists is not None:
            continue
        session.add(
            ModelPlacement(
                node_id=node_id,
                model_name=model_name,
                model_digest=model_digest,
                available=True,
                last_seen_at=now,
            )
        )


def _seed_demo_routing(session: Session) -> None:
    rules = [
        {
            "rule_id": "demo-interactive-local-first",
            "priority_class": "interactive",
            "model_name": "llama3.1:8b",
            "allow_degraded": False,
            "allow_stale": False,
            "minimum_eval_pass_rate": 0.9,
            "nodes": ["demo-control", "demo-worker"],
        },
        {
            "rule_id": "demo-batch-worker-first",
            "priority_class": "batch",
            "model_name": "llama3.1:8b",
            "allow_degraded": True,
            "allow_stale": False,
            "minimum_eval_pass_rate": 0.75,
            "nodes": ["demo-worker", "demo-control"],
        },
    ]

    for rule_data in rules:
        rule = session.get(RoutingRule, rule_data["rule_id"])
        if rule is None:
            rule = RoutingRule(rule_id=rule_data["rule_id"])
            session.add(rule)
        rule.priority_class = rule_data["priority_class"]
        rule.model_name = rule_data["model_name"]
        rule.enabled = True
        rule.allow_degraded = rule_data["allow_degraded"]
        rule.allow_stale = rule_data["allow_stale"]
        rule.allow_unreachable = False
        rule.minimum_eval_pass_rate = rule_data["minimum_eval_pass_rate"]

        existing_nodes = session.scalars(
            select(RoutingRuleNode).where(RoutingRuleNode.rule_id == rule_data["rule_id"])
        ).all()
        if existing_nodes:
            for rule_node in existing_nodes:
                session.delete(rule_node)
            session.flush()
        for index, node_id in enumerate(rule_data["nodes"]):
            session.add(RoutingRuleNode(rule_id=rule_data["rule_id"], node_id=node_id, sort_order=index))


def _seed_demo_runs(session: Session, now: datetime) -> None:
    runs = [
        Run(
            run_id="demo-run-capability-ok",
            source_type="inference",
            detail_type="capability_check",
            source_id="demo:capability:llama3.1",
            node_id="demo-control",
            model_name="llama3.1:8b",
            action_type="infer",
            status="success",
            started_at=now - timedelta(minutes=12),
            ended_at=now - timedelta(minutes=12) + timedelta(seconds=2),
            duration_ms=1840,
            summary="Demo capability check passed on demo-control",
            metadata_json={"response_preview": '{"mode":"ok","json":"yes"}', "demo": True},
        ),
        Run(
            run_id="demo-run-routing-dry-run",
            source_type="agent_action",
            detail_type="agent_action",
            source_id="demo:routing:interactive",
            node_id="demo-worker",
            model_name=None,
            action_type="routing_update",
            # Seeded as a completed lifecycle rather than left mid-flight. The
            # dashboard counts a `submitted_unverified` run as a signal needing
            # attention, so an in-flight example made the demo read as a fleet
            # with an outstanding problem. The two-phase story is kept in the
            # metadata, which is where an operator reads it anyway.
            status="verified",
            started_at=now - timedelta(minutes=7),
            ended_at=now - timedelta(minutes=7) + timedelta(seconds=3),
            duration_ms=2960,
            summary="Demo routing override submitted for remote worker, then verified",
            metadata_json={
                "target_node": "demo-worker",
                "submitted_unverified_at": (now - timedelta(minutes=7)).isoformat(),
                "verified_at": (now - timedelta(minutes=7) + timedelta(seconds=3)).isoformat(),
                "verified": True,
                "demo": True,
            },
        ),
        Run(
            run_id="demo-run-eval-failed",
            source_type="eval",
            detail_type="eval_attempt",
            source_id="demo:eval:json-contract",
            node_id="demo-worker",
            model_name="llama3.1:8b",
            action_type="eval",
            status="failed",
            started_at=now - timedelta(minutes=3),
            ended_at=now - timedelta(minutes=2, seconds=58),
            duration_ms=2120,
            summary="Demo eval failed expected JSON contract",
            metadata_json={
                "suite_id": "demo-suite-json-contracts",
                "suite_name": "Demo JSON Contracts",
                "case_id": "demo-case-answer-shape",
                "case_name": "Answer shape",
                "score": {
                    "passed": False,
                    "score": 0.0,
                    "reason": "expected_subset_mismatch",
                    "missing_or_mismatched": ["answer"],
                },
                "demo": True,
            },
        ),
    ]
    for run in runs:
        if session.get(Run, run.run_id) is None:
            session.add(run)


def _seed_demo_eval_suite(session: Session, now: datetime) -> None:
    if session.get(EvalSuite, "demo-suite-json-contracts") is None:
        session.add(
            EvalSuite(
                suite_id="demo-suite-json-contracts",
                name="Demo JSON Contracts",
                description="Sample prompt pack for checking structured local model responses.",
                created_at=now,
                metadata_json={"demo": True},
            )
        )
    if session.get(EvalCase, "demo-case-answer-shape") is None:
        session.add(
            EvalCase(
                case_id="demo-case-answer-shape",
                suite_id="demo-suite-json-contracts",
                name="Answer shape",
                prompt="Return JSON with an answer field set to 42.",
                expected_json={"answer": 42},
                score_type="json_subset",
                score_config_json={},
                sort_order=1,
            )
        )
    if session.get(EvalSchedule, "demo-schedule-json-contracts") is None:
        session.add(
            EvalSchedule(
                schedule_id="demo-schedule-json-contracts",
                suite_id="demo-suite-json-contracts",
                model_name="llama3.1:8b",
                node_id="demo-worker",
                interval_minutes=60,
                enabled=True,
                auto_execute=False,
                created_at=now,
                updated_at=now,
                next_run_at=now + timedelta(hours=1),
                metadata_json={"demo": True},
            )
        )


def _seed_demo_warning(session: Session, now: datetime) -> None:
    """Seed one acknowledged warning.

    Vantage acknowledges warnings rather than deleting them, and this is the
    example of that. It is seeded `acknowledged`, not `active`, because the
    dashboard counts every active warning as a signal needing attention: an
    active example would make a working demo read as a broken fleet. Acknowledged
    keeps it in the warning history, which is where the behaviour is worth seeing.
    """
    if session.get(WarningRecord, "demo-warning-worker-telemetry") is not None:
        return
    session.add(
        WarningRecord(
            warning_id="demo-warning-worker-telemetry",
            warning_type="demo_acknowledged_example",
            severity="info",
            node_id="demo-worker",
            first_seen_at=now - timedelta(minutes=42),
            last_seen_at=now - timedelta(minutes=37),
            status="acknowledged",
            summary="Example of an acknowledged warning: GPU telemetry timed out once, then recovered.",
            metadata_json={"demo": True},
        )
    )


# Each demo node keeps a stable identity -- same GPU, same memory ceiling, same
# model list -- while the live numbers move. A dashboard whose values never
# change does not look live, and looking live is most of what demo mode is for.
_DEMO_NODE_PROFILES: dict[str, dict] = {
    "demo-control": {
        "gpu_name": "NVIDIA RTX 5090",
        "gpu_memory_total_mb": 32768,
        "gpu_temperature_c": 54,
        "cpu_usage_percent": 18,
        "memory_used_mb": 18432,
        "models": [
            {"name": "llama3.1:8b", "digest": "sha256:demo111"},
            {"name": "qwen2.5-coder:14b", "digest": "sha256:demo222"},
        ],
    },
    "demo-worker": {
        "gpu_name": "NVIDIA RTX 3090",
        "gpu_memory_total_mb": 24576,
        "gpu_temperature_c": 61,
        "cpu_usage_percent": 37,
        "memory_used_mb": 28672,
        "models": [{"name": "llama3.1:8b", "digest": "sha256:demo111"}],
    },
}

_DEFAULT_DEMO_PROFILE: dict = {
    "gpu_name": "NVIDIA RTX 4080",
    "gpu_memory_total_mb": 16384,
    "gpu_temperature_c": 57,
    "cpu_usage_percent": 24,
    "memory_used_mb": 12288,
    "models": [{"name": "llama3.1:8b", "digest": "sha256:demo111"}],
}


def _demo_phase(node_id: str, now: datetime) -> float:
    """A smooth 0..1 wave, offset per node so nodes do not move in lockstep.

    Derived from the clock rather than from `random`, so two calls in the same
    moment agree and a test can pin the value by pinning the time.
    """
    offset = int(hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:8], 16) % 60
    seconds = (int(now.timestamp()) + offset) % 120
    return (math.sin(seconds / 120 * 2 * math.pi) + 1) / 2


def collect_demo_snapshot(node: Node, now: datetime | None = None) -> dict:
    """Return a synthetic observation of `node`, shaped like a collector's.

    Stands in for `collect_local_snapshot` / `collect_remote_snapshot` while demo
    mode is on. The result is deliberately healthy: `ollama_json["status"]` is
    `ok`, so `classify_health` reports healthy, and `captured_at` is now, so the
    node stays live instead of ageing into stale and then unreachable.
    """
    now = now or datetime.now(UTC)
    profile = _DEMO_NODE_PROFILES.get(node.node_id, _DEFAULT_DEMO_PROFILE)
    phase = _demo_phase(node.node_id, now)

    gpu_memory_used_mb = int(profile["gpu_memory_total_mb"] * (0.42 + 0.16 * phase))

    return {
        "node_id": node.node_id,
        "captured_at": now,
        "gpu_json": [
            {
                "name": profile["gpu_name"],
                "memory_total_mb": profile["gpu_memory_total_mb"],
                "memory_used_mb": gpu_memory_used_mb,
                "temperature_c": round(profile["gpu_temperature_c"] + 4 * phase),
                "utilization_percent": round(30 + 45 * phase),
            }
        ],
        "cpu_json": {"usage_percent": round(profile["cpu_usage_percent"] + 9 * phase)},
        "memory_json": {"used_mb": int(profile["memory_used_mb"] * (0.92 + 0.12 * phase))},
        "ollama_json": {
            "status": "ok",
            "base_urls": [node.base_url],
            "models": [dict(model) for model in profile["models"]],
            "errors": [],
        },
        "runs_json": [],
    }
