from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
import os
import threading
import time

from fastapi import HTTPException, Request

_state_lock = threading.Lock()
_request_windows: dict[str, deque[float]] = {}
_semaphore: threading.BoundedSemaphore | None = None
_semaphore_limit: int | None = None


def _bounded_env_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(value, maximum))


class AgentResourceLease:
    def __init__(self, semaphore: threading.BoundedSemaphore) -> None:
        self._semaphore = semaphore
        self._released = False

    def release(self) -> None:
        if not self._released:
            self._semaphore.release()
            self._released = True


@dataclass(frozen=True)
class AgentResourceLimitResult:
    lease: AgentResourceLease | None
    reason: str | None = None


def acquire_agent_operation(source: str, *, now: float | None = None) -> AgentResourceLimitResult:
    global _semaphore, _semaphore_limit

    current_time = time.monotonic() if now is None else now
    rate_limit = _bounded_env_int(
        "VANTAGE_AGENT_LLM_REQUESTS_PER_MINUTE",
        30,
        minimum=1,
        maximum=1000,
    )
    concurrency_limit = _bounded_env_int(
        "VANTAGE_AGENT_LLM_MAX_CONCURRENCY",
        1,
        minimum=1,
        maximum=4,
    )
    with _state_lock:
        window = _request_windows.setdefault(source, deque())
        while window and current_time - window[0] >= 60:
            window.popleft()
        if len(window) >= rate_limit:
            return AgentResourceLimitResult(lease=None, reason="rate")
        window.append(current_time)

        if _semaphore is None or _semaphore_limit != concurrency_limit:
            _semaphore = threading.BoundedSemaphore(concurrency_limit)
            _semaphore_limit = concurrency_limit
        semaphore = _semaphore

    if not semaphore.acquire(blocking=False):
        return AgentResourceLimitResult(lease=None, reason="concurrency")
    return AgentResourceLimitResult(lease=AgentResourceLease(semaphore))


def require_agent_operation_capacity(request: Request) -> Iterator[None]:
    source = request.client.host if request.client else "unknown"
    result = acquire_agent_operation(source)
    if result.lease is None:
        detail = (
            "Agent LLM request rate limit exceeded"
            if result.reason == "rate"
            else "Agent LLM concurrency limit reached"
        )
        raise HTTPException(
            status_code=429,
            detail=detail,
            headers={"Retry-After": "60" if result.reason == "rate" else "5"},
        )
    try:
        yield
    finally:
        result.lease.release()


def clear_agent_resource_limit_state() -> None:
    global _semaphore, _semaphore_limit
    with _state_lock:
        _request_windows.clear()
        _semaphore = None
        _semaphore_limit = None
