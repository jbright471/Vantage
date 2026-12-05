"""The SSE broker every connected console sits behind.

`EventBroker` is twenty statements and half of them were uncovered: the fan-out
itself, and the `finally` that removes a departed subscriber's queue. That
`finally` is the piece deciding whether a closed browser tab leaves behind a
queue that `publish` then fills forever.
"""

import asyncio
from contextlib import aclosing
import json

from backend.app.services.events import EventBroker, serialize_sse


def test_a_subscriber_is_handed_the_current_state_before_any_event() -> None:
    """A console that joined mid-stream must not have to guess the fleet's state."""

    async def scenario() -> dict:
        broker = EventBroker()
        async with aclosing(broker.subscribe({"nodes": [], "runs": []})) as stream:
            return await anext(stream)

    assert asyncio.run(scenario()) == {"event": "full_state", "data": {"nodes": [], "runs": []}}


def test_events_published_after_subscribing_arrive_in_order() -> None:
    async def scenario() -> list[dict]:
        broker = EventBroker()
        async with aclosing(broker.subscribe({})) as stream:
            await anext(stream)
            await broker.publish("node_updated", {"node_id": "first"})
            await broker.publish("node_updated", {"node_id": "second"})
            return [await anext(stream), await anext(stream)]

    assert asyncio.run(scenario()) == [
        {"event": "node_updated", "data": {"node_id": "first"}},
        {"event": "node_updated", "data": {"node_id": "second"}},
    ]


def test_one_event_reaches_every_subscriber() -> None:
    """Two consoles open on the same fleet both have to see the change."""

    async def scenario() -> list[dict]:
        broker = EventBroker()
        async with aclosing(broker.subscribe({})) as first, aclosing(broker.subscribe({})) as second:
            await anext(first)
            await anext(second)
            await broker.publish("run_finished", {"run_id": "run-1"})
            return [await anext(first), await anext(second)]

    received = asyncio.run(scenario())

    assert received[0] == received[1] == {"event": "run_finished", "data": {"run_id": "run-1"}}


def test_a_departed_subscriber_stops_being_published_to() -> None:
    """The leak this `finally` prevents.

    Without it, every closed tab leaves a queue behind that nothing ever drains
    and `publish` keeps appending to — unbounded growth driven by ordinary use,
    not by an attacker.
    """

    async def scenario() -> int:
        broker = EventBroker()
        async with aclosing(broker.subscribe({})) as staying:
            await anext(staying)
            leaving = broker.subscribe({})
            await anext(leaving)
            assert len(broker._queues) == 2

            await leaving.aclose()

            await broker.publish("node_updated", {"node_id": "still-delivered"})
            assert await anext(staying) == {"event": "node_updated", "data": {"node_id": "still-delivered"}}
            return len(broker._queues)

    assert asyncio.run(scenario()) == 1


def test_publishing_with_nobody_listening_is_not_an_error() -> None:
    """The state of a control plane nobody has opened yet, and of one everybody left."""

    async def scenario() -> None:
        broker = EventBroker()
        await broker.publish("node_updated", {"node_id": "unheard"})

    asyncio.run(scenario())


def test_the_last_subscriber_leaving_empties_the_broker() -> None:
    async def scenario() -> int:
        broker = EventBroker()
        stream = broker.subscribe({})
        await anext(stream)
        await stream.aclose()
        return len(broker._queues)

    assert asyncio.run(scenario()) == 0


def test_serialize_sse_writes_the_wire_format_a_browser_expects() -> None:
    """Two labelled lines and a blank one. A missing newline breaks every client."""
    frame = serialize_sse({"event": "full_state", "data": {"nodes": []}})

    assert frame == 'event: full_state\ndata: {"nodes": []}\n\n'


def test_a_payload_cannot_forge_a_second_event() -> None:
    """SSE frames are newline-delimited, and node names come from the fleet.

    A display name carrying a raw newline could otherwise close its own frame
    early and open another one the console would read as a separate event.
    `json.dumps` escapes the newline, so the frame stays one frame.
    """
    hostile = "ok\nevent: forged\ndata: {}\n\n"

    frame = serialize_sse({"event": "node_updated", "data": {"display_name": hostile}})
    lines = frame.split("\n")

    assert len(lines) == 4, "a single frame is two lines, a terminator and nothing after it"
    assert lines[0] == "event: node_updated"
    assert lines[1].startswith("data: ")
    assert lines[2:] == ["", ""]
    assert json.loads(lines[1].removeprefix("data: "))["display_name"] == hostile
