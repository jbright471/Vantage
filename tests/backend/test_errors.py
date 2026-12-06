import json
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


# --- The paths that used to leak raw host errors into API responses -------------
#
# The marker to beat is the string a newcomer actually saw on a clean first run:
# "[WinError 10061] No connection could be made because the target machine
# actively refused it".

RAW_OS_ERROR_MARKERS = ("WinError", "Errno", "actively refused", "Traceback")


def assert_no_raw_os_error(blob: str) -> None:
    leaked = [marker for marker in RAW_OS_ERROR_MARKERS if marker in blob]
    assert leaked == [], f"raw OS error reached a response: {leaked}"


def test_local_collector_reports_an_unreachable_endpoint_without_the_os_error(monkeypatch) -> None:
    import httpx

    from backend.app.collectors.local import collect_local_snapshot

    def refuse(url: str, timeout: float):
        raise httpx.ConnectError(
            "[WinError 10061] No connection could be made because the target machine actively refused it"
        )

    monkeypatch.setattr("backend.app.collectors.local.httpx.get", refuse)

    snapshot = collect_local_snapshot("control-plane", ["http://127.0.0.1:11400"])

    assert snapshot["ollama_json"]["status"] == "error"
    reported = snapshot["ollama_json"]["errors"][0]
    assert reported["base_url"] == "http://127.0.0.1:11400"
    assert reported["error"] == "Could not open a connection to the endpoint. (ConnectError)"
    assert_no_raw_os_error(json.dumps(snapshot, default=str))


def test_agent_auth_warning_keeps_its_authored_message() -> None:
    """AgentAuthenticationError is operator-visible, so its text is the point."""
    from backend.app.collectors.remote import AgentAuthenticationError
    from backend.app.services.runtime import build_agent_auth_warning

    warning = build_agent_auth_warning(
        "worker-01",
        AgentAuthenticationError("Remote agent rejected authentication for http://192.0.2.20:9110/gpu"),
    )

    assert warning["metadata_json"]["error"] == ("Remote agent rejected authentication for http://192.0.2.20:9110/gpu")


def test_agent_auth_warning_classifies_anything_else() -> None:
    from backend.app.services.runtime import build_agent_auth_warning

    warning = build_agent_auth_warning("worker-01", ConnectionResetError(104, "Connection reset by peer"))

    assert warning["metadata_json"]["error"] == "The endpoint reset the connection. (ConnectionResetError)"


def test_eval_service_errors_stay_operator_visible() -> None:
    """Vantage's own eval messages must survive describe_exception.

    These were bare RuntimeErrors. Routing the eval paths through
    describe_exception would have flattened them to "RuntimeError. See the
    control-plane log for detail." -- losing a message that actually told the
    operator what to do.
    """
    from backend.app.errors import (
        LocalEvalEndpointsExhausted,
        NoEnabledEndpointsError,
        ResponseTooLargeError,
    )

    cases = [
        ResponseTooLargeError("LLM response exceeded the configured size limit"),
        NoEnabledEndpointsError("No enabled local Ollama endpoints are available for eval execution"),
        LocalEvalEndpointsExhausted("Local Ollama eval failed on all configured endpoints: []"),
    ]
    for exc in cases:
        assert describe_exception(exc, context="eval") == str(exc)
        # Existing `except RuntimeError` clauses must keep catching them.
        assert isinstance(exc, RuntimeError)


def test_invalid_regex_is_still_reported_verbatim() -> None:
    """The one deliberate exception to the rule.

    `re.error` describes the pattern the operator typed. It names no host and no
    path, and replacing it with "ValueError, see the log" would make an
    operator-fixable mistake unfixable.
    """
    from backend.app.services.evals import score_eval_response

    result = score_eval_response("anything", "regex", {}, {"pattern": "(unclosed"})

    assert result["reason"] == "invalid_regex"
    assert "unterminated subpattern" in result["error"] or "missing )" in result["error"]
    assert_no_raw_os_error(result["error"])
