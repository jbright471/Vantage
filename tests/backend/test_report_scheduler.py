"""The scheduled operator report: the flag, the file, and the loop.

Everything but the imports was uncovered. The parts worth pinning are the ones
that decide whether a single failed report takes down every later one, and
whether shutting the control plane down waits out the full interval.
"""

import asyncio
from contextlib import contextmanager
import logging
from pathlib import Path
import re
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import BootstrapConfig
from backend.app.models import Base
from backend.app.services.demo import seed_demo_data
from backend.app.workers.report_scheduler import (
    REPORT_OUTPUT_DIR_ENV,
    REPORT_SCHEDULE_ENABLED_ENV,
    report_scheduler_enabled,
    report_scheduler_worker,
    run_scheduled_report_once,
    stop_report_scheduler_task,
)

REPORT_NAME = re.compile(r"^vantage-operator-report-\d{8}-\d{6}\.md$")
RUN_ONCE = "backend.app.workers.report_scheduler.run_scheduled_report_once"


def build_session_factory():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_the_scheduler_is_off_unless_it_is_switched_on(monkeypatch) -> None:
    """A fresh install must not start writing files into the working directory."""
    monkeypatch.delenv(REPORT_SCHEDULE_ENABLED_ENV, raising=False)

    assert report_scheduler_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on", "On"])
def test_the_documented_spellings_all_switch_it_on(monkeypatch, value: str) -> None:
    monkeypatch.setenv(REPORT_SCHEDULE_ENABLED_ENV, value)

    assert report_scheduler_enabled() is True


@pytest.mark.parametrize("value", ["0", "false", "no", "off", "", "2", "enabled", "sure"])
def test_anything_else_leaves_it_off(monkeypatch, value: str) -> None:
    """Including spellings an operator might reasonably expect to work.

    `enabled` reads as on and is not, which is a documentation problem rather
    than a code one. It is pinned here so the behaviour is at least known.
    """
    monkeypatch.setenv(REPORT_SCHEDULE_ENABLED_ENV, value)

    assert report_scheduler_enabled() is False


def test_a_report_is_written_into_the_configured_directory(monkeypatch, tmp_path) -> None:
    output_dir = tmp_path / "scheduled-reports"
    monkeypatch.setenv(REPORT_OUTPUT_DIR_ENV, str(output_dir))
    session_factory = build_session_factory()
    with session_factory() as session:
        seed_demo_data(session)
        session.commit()

    path = run_scheduled_report_once(session_factory)

    assert path.parent == output_dir.resolve(), "the directory is created, not assumed to exist"
    assert REPORT_NAME.match(path.name), f"{path.name} is not a timestamped report name"
    assert path.read_text(encoding="utf-8").startswith("# Vantage Operator Report")


def test_the_report_holds_the_fleet_it_was_run_against(monkeypatch, tmp_path) -> None:
    """Otherwise a scheduled report could succeed while reporting on nothing."""
    monkeypatch.setenv(REPORT_OUTPUT_DIR_ENV, str(tmp_path))
    session_factory = build_session_factory()
    with session_factory() as session:
        seed_demo_data(session)
        session.commit()

    report = run_scheduled_report_once(session_factory).read_text(encoding="utf-8")

    assert "demo-control" in report
    assert "demo-worker" in report


def test_the_session_is_closed_once_the_report_is_built(monkeypatch, tmp_path) -> None:
    """An hourly worker that leaks a session leaks one every hour, unprompted."""
    monkeypatch.setenv(REPORT_OUTPUT_DIR_ENV, str(tmp_path))
    real_factory = build_session_factory()
    lifecycle: list[str] = []

    @contextmanager
    def recording_factory():
        with real_factory() as session:
            lifecycle.append("opened")
            yield session
        lifecycle.append("closed")

    run_scheduled_report_once(recording_factory)

    assert lifecycle == ["opened", "closed"]


def test_the_worker_writes_its_first_report_without_waiting_an_interval(monkeypatch) -> None:
    """An hour of silence after startup would look like a broken scheduler."""
    intervals: list[int] = []

    async def scenario() -> None:
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        def report_once(session_factory):
            intervals.append(len(intervals))
            loop.call_soon_threadsafe(stop_event.set)
            return Path("vantage-operator-report-20261205-120000.md")

        monkeypatch.setattr(RUN_ONCE, report_once)
        await asyncio.wait_for(
            report_scheduler_worker(
                stop_event,
                BootstrapConfig(report_schedule_interval_seconds=3600),
                session_factory=lambda: None,
            ),
            timeout=5,
        )

    asyncio.run(scenario())

    assert intervals == [0], "the loop reports first and waits afterwards"


def test_a_failed_report_does_not_take_the_loop_down(monkeypatch, caplog) -> None:
    """One unbuildable report must not end every later one.

    The interval is dropped to zero by assignment because `BootstrapConfig`
    floors it at 60 and this test has to reach a second tick; in production the
    loop always waits at least a minute between reports.
    """
    calls: list[str] = []

    async def scenario() -> None:
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        def flaky(session_factory):
            if not calls:
                calls.append("raised")
                raise RuntimeError("the report could not be built")
            calls.append("succeeded")
            loop.call_soon_threadsafe(stop_event.set)
            return Path("vantage-operator-report-20261205-120000.md")

        monkeypatch.setattr(RUN_ONCE, flaky)
        config = BootstrapConfig(report_schedule_interval_seconds=60)
        config.report_schedule_interval_seconds = 0
        await asyncio.wait_for(
            report_scheduler_worker(stop_event, config, session_factory=lambda: None),
            timeout=5,
        )

    with caplog.at_level(logging.ERROR, logger="vantage.report_scheduler"):
        asyncio.run(scenario())

    assert calls[0] == "raised"
    assert "succeeded" in calls, "the loop carried on to a later tick"
    assert "scheduled_report_failed" in caplog.text, "a swallowed failure must still be visible"


def test_stopping_the_worker_does_not_wait_out_the_interval(monkeypatch) -> None:
    """Shutdown must not block for an hour.

    The loop waits on the stop event with a timeout rather than sleeping. Change
    that to `asyncio.sleep(interval)` and the process hangs on exit for up to the
    full interval — this test times out instead.
    """

    async def scenario() -> float:
        stop_event = asyncio.Event()
        monkeypatch.setattr(
            RUN_ONCE,
            lambda session_factory: Path("vantage-operator-report-20261205-120000.md"),
        )
        task = asyncio.create_task(
            report_scheduler_worker(
                stop_event,
                BootstrapConfig(report_schedule_interval_seconds=3600),
                session_factory=lambda: None,
            )
        )
        await asyncio.sleep(0.1)

        started = time.monotonic()
        await asyncio.wait_for(stop_report_scheduler_task(task, stop_event), timeout=5)
        return time.monotonic() - started

    assert asyncio.run(scenario()) < 1, "shutdown waited on the interval instead of the event"


def test_stopping_an_already_cancelled_worker_is_not_an_error() -> None:
    """Shutdown runs after whatever else has already torn the loop down."""

    async def scenario() -> bool:
        stop_event = asyncio.Event()

        async def never_finishes() -> None:
            await asyncio.Event().wait()

        task = asyncio.create_task(never_finishes())
        await asyncio.sleep(0)
        task.cancel()

        await stop_report_scheduler_task(task, stop_event)
        return stop_event.is_set()

    assert asyncio.run(scenario()) is True
