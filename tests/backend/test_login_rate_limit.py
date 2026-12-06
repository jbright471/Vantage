"""The login failure table is keyed by client address and must stay bounded.

The control plane is a single process with no shared store, so an unbounded
table here is a memory-exhaustion path reachable without authenticating.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from backend.app.security import control_plane


@pytest.fixture(autouse=True)
def clean_table() -> Iterator[None]:
    control_plane._login_failures.clear()
    yield
    control_plane._login_failures.clear()


def fail(source: str, at: float) -> None:
    control_plane.record_login_failure(source, now=at)


def test_checking_the_limit_does_not_create_an_entry() -> None:
    """Every login attempt calls this; it must not allocate for unknown sources."""
    assert control_plane.login_rate_limited("198.51.100.7", now=0.0) is False
    assert control_plane.tracked_login_sources() == 0


def test_failures_within_the_window_trip_the_limit() -> None:
    for index in range(control_plane.LOGIN_MAX_FAILURES):
        fail("198.51.100.7", at=float(index))

    assert control_plane.login_rate_limited("198.51.100.7", now=10.0) is True
    assert control_plane.login_rate_limited("198.51.100.8", now=10.0) is False


def test_one_failure_short_of_the_limit_is_allowed() -> None:
    for index in range(control_plane.LOGIN_MAX_FAILURES - 1):
        fail("198.51.100.7", at=float(index))

    assert control_plane.login_rate_limited("198.51.100.7", now=10.0) is False


def test_the_block_expires_and_the_entry_is_reclaimed() -> None:
    for index in range(control_plane.LOGIN_MAX_FAILURES):
        fail("198.51.100.7", at=float(index))
    assert control_plane.login_rate_limited("198.51.100.7", now=10.0) is True

    later = control_plane.LOGIN_WINDOW_SECONDS + 100.0
    assert control_plane.login_rate_limited("198.51.100.7", now=later) is False
    # Not merely unblocked: the row is gone, or expiry would still leak memory.
    assert control_plane.tracked_login_sources() == 0


def test_a_successful_login_clears_the_source() -> None:
    fail("198.51.100.7", at=1.0)
    control_plane.clear_login_failures("198.51.100.7")

    assert control_plane.tracked_login_sources() == 0


def test_a_spray_from_many_addresses_cannot_grow_the_table_without_bound() -> None:
    cap = control_plane.LOGIN_TRACKED_SOURCES_MAX
    for index in range(cap * 2):
        fail(f"203.0.113.{index}", at=1.0)

    assert control_plane.tracked_login_sources() <= cap


def test_eviction_under_pressure_keeps_the_active_attacker_blocked() -> None:
    """Dropping the newest entries would let a sprayer clear their own block."""
    attacker = "203.0.113.1"
    for index in range(control_plane.LOGIN_MAX_FAILURES):
        fail(attacker, at=1000.0 + index)
    assert control_plane.login_rate_limited(attacker, now=1010.0) is True

    # A flood of other addresses, every one of them older than the attacker's.
    for index in range(control_plane.LOGIN_TRACKED_SOURCES_MAX * 2):
        fail(f"198.51.100.{index}", at=900.0)

    assert control_plane.tracked_login_sources() <= control_plane.LOGIN_TRACKED_SOURCES_MAX
    assert control_plane.login_rate_limited(attacker, now=1010.0) is True


def test_expired_sources_are_reclaimed_before_live_ones_are_evicted() -> None:
    for index in range(control_plane.LOGIN_TRACKED_SOURCES_MAX):
        fail(f"198.51.100.{index}", at=0.0)

    recent = control_plane.LOGIN_WINDOW_SECONDS + 50.0
    fail("203.0.113.9", at=recent)

    # Everything seeded at 0.0 has aged out, so the table collapses to the one
    # live source rather than evicting it to stay under the cap.
    assert control_plane.tracked_login_sources() == 1
    assert control_plane.login_rate_limited("203.0.113.9", now=recent) is False
