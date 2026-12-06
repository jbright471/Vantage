"""A worker with no NVIDIA GPU must still report the models it is serving.

Found by a clean install on a CPU-only Linux VM. The node showed `degraded`
with an empty model list, while the snapshot stored in the database plainly
held the model the worker was serving. Three things composed into it:

1. the agent's `get_gpu_stats()` ran `nvidia-smi` unguarded, so a host without
   NVIDIA tooling returned 500 from `/gpu`
2. `collect_remote_snapshot` set `ollama_json.status` to `error` when *any*
   collector failed, which conflated a failed GPU probe with an untrustworthy
   model list
3. `persist_node_observation` records model placements only when that status is
   `ok`, so the models were read, stored in the snapshot, and then discarded

Nothing logged the discard. The Models surface, routing and evals saw nothing
on that node, permanently, on every CPU-only worker and every VM.

These tests pin each link and the behaviour they compose into.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import subprocess

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.models import Base, ModelPlacement, Node, NodeSnapshot
from backend.app.services.polling import classify_health
from backend.app.services.runtime import collect_remote_snapshot, persist_node_observation

AGENT_URL = "http://192.0.2.40:9110"


class FakeAgentClient:
    """Stands in for `RemoteAgentClient`, failing whichever call the test names."""

    def __init__(self, *, fail: set[str] | None = None, models: list[dict] | None = None) -> None:
        self.fail = fail or set()
        # The shape the real agent returns, taken from a live worker rather than
        # guessed: `model_name` and `model_digest`, not `name` and `digest`.
        self.models = (
            models if models is not None else [{"model_name": "gemma3:1b", "model_digest": "abc123", "available": True}]
        )

    async def _maybe(self, name: str, payload: dict) -> dict:
        if name in self.fail:
            raise RuntimeError(f"{name} probe failed")
        return payload

    async def fetch_health(self) -> dict:
        return await self._maybe("health", {"status": "ok", "node_id": "vm-worker"})

    async def fetch_gpu(self) -> dict:
        return await self._maybe("gpu", {"gpus": []})

    async def fetch_models(self) -> dict:
        return await self._maybe("models", {"models": self.models})

    async def fetch_runs(self) -> dict:
        return await self._maybe("runs", {"runs": []})


def remote_node() -> Node:
    return Node(
        node_id="vm-worker",
        display_name="VM Worker",
        base_url=AGENT_URL,
        role="remote",
    )


def snapshot(**kwargs) -> dict:
    return asyncio.run(collect_remote_snapshot(remote_node(), FakeAgentClient(**kwargs)))


def test_a_failed_gpu_probe_does_not_discard_the_model_list() -> None:
    """The bug, stated as the behaviour it broke."""
    result = snapshot(fail={"gpu"})

    assert result["ollama_json"]["status"] == "ok", "a GPU probe says nothing about the model list"
    assert [model["name"] for model in result["ollama_json"]["models"]] == ["gemma3:1b"]


def test_a_failed_gpu_probe_is_still_reported() -> None:
    """Keeping the inventory must not mean hiding the failure.

    The fix narrows what a failure invalidates, not whether it is surfaced.
    """
    result = snapshot(fail={"gpu"})

    sources = [error["source"] for error in result["ollama_json"]["errors"]]
    assert "gpu" in sources
    assert result["gpu_json"] == []


def test_a_failed_gpu_probe_still_degrades_the_node() -> None:
    """The half of this the first fix got wrong.

    Making the inventory survive a failed GPU probe also made the node read as
    healthy, because `classify_health` looked only at `ollama_json.status`. A
    broken NVIDIA driver would then stop degrading the node and routing would
    stop excluding it -- trading a silent empty inventory for a silently
    healthy broken node.

    The two questions are now answered separately: `status` says whether the
    model list can be trusted, and health says whether everything the node was
    asked for actually answered.
    """
    assert classify_health(snapshot(fail={"gpu"})) == "degraded"
    assert classify_health(snapshot(fail={"runs"})) == "degraded"
    assert classify_health(snapshot()) == "healthy"


def test_a_failed_models_fetch_does_invalidate_the_inventory() -> None:
    """The status still means something: this is the case it exists for."""
    result = snapshot(fail={"models"})

    assert result["ollama_json"]["status"] == "error"
    assert result["ollama_json"]["models"] == []


def test_a_failed_health_check_also_invalidates_the_inventory() -> None:
    """A node that cannot say it is healthy is not a node to trust a list from."""
    result = snapshot(fail={"health"})

    assert result["ollama_json"]["status"] == "error"


def test_a_failed_runs_fetch_leaves_the_inventory_alone() -> None:
    result = snapshot(fail={"runs"})

    assert result["ollama_json"]["status"] == "ok"
    assert result["runs_json"] == []


def test_placements_are_recorded_for_a_worker_with_no_gpu() -> None:
    """End to end: the composed behaviour an operator actually sees.

    This is the one that would have caught it. The two tests above pin the
    pieces; a model placement reaching the database is what makes the Models
    surface, routing and evals able to see the node at all.
    """
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    raw = snapshot(fail={"gpu"})
    raw["captured_at"] = datetime.now(UTC)

    with factory() as session:
        node = remote_node()
        session.add(node)
        session.commit()
        persist_node_observation(session, node, raw)
        session.commit()

        placements = session.scalars(select(ModelPlacement)).all()
        stored = session.scalars(select(NodeSnapshot)).all()

    assert [placement.model_name for placement in placements] == ["gemma3:1b"]
    assert placements[0].available is True
    assert [row.health_status for row in stored] == ["degraded"], (
        "the inventory survives the failed GPU probe, but the node must not read as healthy"
    )


def test_the_agent_reports_no_gpus_rather_than_failing_without_nvidia_smi(monkeypatch) -> None:
    """A host without nvidia-smi has no NVIDIA GPUs. That is a fact, not an error."""
    from agent.app import collectors

    def no_such_binary(*args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", "nvidia-smi")

    monkeypatch.setattr(subprocess, "run", no_such_binary)

    assert collectors.get_gpu_stats() == []


def test_a_broken_nvidia_smi_still_raises(monkeypatch) -> None:
    """Present but failing is a driver or permission problem, and must surface.

    Swallowing this too would turn a real GPU fault into a node that quietly
    reports no GPUs, which is the same class of silence the fix set out to
    remove.
    """
    from agent.app import collectors

    def broken(*args, **kwargs):
        raise subprocess.CalledProcessError(9, "nvidia-smi", stderr="driver mismatch")

    monkeypatch.setattr(subprocess, "run", broken)

    try:
        collectors.get_gpu_stats()
    except subprocess.CalledProcessError:
        return
    raise AssertionError("a failing nvidia-smi must not be reported as no GPUs")
