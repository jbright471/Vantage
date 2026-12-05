import logging

from backend.app.errors import (
    CapabilityHandshakeError,
    OperatorVisibleError,
    ResponseTooLargeError,
    describe_exception,
)


def test_operator_visible_message_is_returned_verbatim() -> None:
    exc = CapabilityHandshakeError("Capability response failed the deterministic handshake: mode")
    assert describe_exception(exc, context="capability check") == (
        "Capability response failed the deterministic handshake: mode"
    )


def test_operator_visible_subclasses_keep_their_builtin_behaviour() -> None:
    # Existing `except ValueError` / `except RuntimeError` clauses must still catch these.
    assert isinstance(CapabilityHandshakeError("x"), ValueError)
    assert isinstance(ResponseTooLargeError("x"), RuntimeError)
    assert isinstance(CapabilityHandshakeError("x"), OperatorVisibleError)


def test_known_failures_are_described_in_plain_words() -> None:
    assert describe_exception(ConnectionRefusedError(61, "Connection refused"), context="poll") == (
        "The endpoint refused the connection. (ConnectionRefusedError)"
    )
    assert describe_exception(TimeoutError(), context="poll") == (
        "The endpoint did not respond in time. (TimeoutError)"
    )


def test_unknown_failures_name_their_class_and_point_at_the_log() -> None:
    reported = describe_exception(RuntimeError("/opt/vantage/token.secret is unreadable"), context="poll")
    assert reported == "RuntimeError. See the control-plane log for detail."
    assert "token.secret" not in reported


def test_the_full_exception_reaches_the_log(caplog) -> None:
    with caplog.at_level(logging.WARNING, logger="vantage.errors"):
        describe_exception(RuntimeError("/opt/vantage/token.secret is unreadable"), context="node poll")

    record = next(r for r in caplog.records if r.name == "vantage.errors")
    assert "node poll" in record.getMessage()
    assert record.exc_info is not None
    assert "token.secret" in str(record.exc_info[1])
