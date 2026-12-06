"""Operator-facing error description.

Vantage is an operator console, so a failure has to say enough for the operator to
act on it. Raw exception text is the wrong way to do that: it can carry host paths,
internal addresses and library internals into an HTTP response, and it reads like a
stack trace rather than a diagnosis.

Failures are therefore split in two:

* ``OperatorVisibleError`` and its subclasses carry a message Vantage itself wrote
  for the operator. That message is returned as-is.
* Everything else is described by its exception class, mapped to a plain sentence.
  The exception itself, traceback included, goes to the control-plane log, where the
  JSON formatter records it under ``exception``.

``describe_exception`` is the only way an error should reach a response body.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("vantage.errors")


class OperatorVisibleError(Exception):
    """An error whose message Vantage authored and may show to the operator.

    Subclasses mix in the builtin they stand in for, so existing ``except``
    clauses keep working.
    """

    def __init__(self, operator_message: str) -> None:
        super().__init__(operator_message)
        self.operator_message = operator_message


class OperatorVisibleValueError(OperatorVisibleError, ValueError):
    """A validation failure whose message Vantage wrote for the operator."""


class UnknownResourceError(OperatorVisibleValueError):
    """A named schedule, suite, node or model does not exist.

    A distinct type so an API handler can answer 404 by asking what the error
    is, rather than by matching the start of its message.
    """


class CapabilityHandshakeError(OperatorVisibleError, ValueError):
    """A model answered the capability handshake with something unexpected."""


class ResponseTooLargeError(OperatorVisibleError, RuntimeError):
    """A model returned more than the configured response ceiling allows."""


class NoEnabledEndpointsError(OperatorVisibleError, RuntimeError):
    """Every configured endpoint for this operation is disabled."""


class LocalEvalEndpointsExhausted(OperatorVisibleError, RuntimeError):
    """Every enabled local endpoint was tried and each one failed."""


# Keyed by exception class name so that nothing flows from the exception object
# into the response. Each entry is a diagnosis an operator can act on.
_DESCRIPTIONS: dict[str, str] = {
    "ConnectError": "Could not open a connection to the endpoint.",
    "ConnectTimeout": "The endpoint did not accept a connection in time.",
    "ConnectionRefusedError": "The endpoint refused the connection.",
    "ConnectionResetError": "The endpoint reset the connection.",
    "HTTPStatusError": "The endpoint answered with an HTTP error status.",
    "JSONDecodeError": "The endpoint returned a body that is not valid JSON.",
    "OSError": "The operating system refused the network call.",
    "PoolTimeout": "No connection became free before the timeout.",
    "ReadTimeout": "The endpoint accepted the connection but did not answer in time.",
    "RemoteProtocolError": "The endpoint broke the HTTP protocol mid-response.",
    "TimeoutError": "The endpoint did not respond in time.",
    "UnsupportedProtocol": "The endpoint URL uses a scheme Vantage cannot call.",
    "ValidationError": "The endpoint returned a body Vantage could not read.",
    "WriteTimeout": "The request could not be written before the timeout.",
}


def describe_exception(exc: BaseException, *, context: str) -> str:
    """Log ``exc`` in full and return a message safe to put in a response body.

    ``context`` names the operation that failed, e.g. ``"capability check"``. It
    only ever reaches the log.
    """
    logger.warning("%s failed", context, exc_info=exc)

    if isinstance(exc, OperatorVisibleError):
        return exc.operator_message

    name = type(exc).__name__
    described = _DESCRIPTIONS.get(name)
    if described is None:
        return f"{name}. See the control-plane log for detail."
    return f"{described} ({name})"
