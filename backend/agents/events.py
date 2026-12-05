"""Event emission for the agent, decoupled from where events end up.

`InMemoryEventSink` is the default so the agent is testable without
MongoDB. Once the persistence layer exists, pass a Mongo-backed sink
implementing the same `emit` method -- nothing in the agent changes.
"""

from __future__ import annotations

import itertools
import uuid
from typing import Any, Optional, Protocol

from backend.schemas import Event


class EventSink(Protocol):
    def emit(self, event: Event) -> None: ...


class InMemoryEventSink:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def emit(self, event: Event) -> None:
        self.events.append(event)


class CompositeEventSink:
    """Fans one event out to several sinks, e.g. an in-memory/broadcast sink
    for live SSE plus a Mongo-backed sink for persistence at the same time."""

    def __init__(self, sinks: list[EventSink]) -> None:
        self._sinks = sinks

    def emit(self, event: Event) -> None:
        for sink in self._sinks:
            sink.emit(event)


class EventLogger:
    """Assigns identity and monotonic sequence numbers, then hands events to a sink."""

    def __init__(self, sink: EventSink, *, run_id: str, agent_id: str, task_id: str, start_sequence: int = 1) -> None:
        self._sink = sink
        self._run_id = run_id
        self._agent_id = agent_id
        self._task_id = task_id
        self._sequence = itertools.count(start_sequence)

    def log(
        self,
        event_type: str,
        *,
        tool_name: Optional[str] = None,
        payload: Optional[dict[str, Any]] = None,
        status: str = "ok",
        error: Optional[str] = None,
    ) -> Event:
        event = Event(
            event_id=str(uuid.uuid4()),
            run_id=self._run_id,
            agent_id=self._agent_id,
            task_id=self._task_id,
            sequence=next(self._sequence),
            event_type=event_type,
            tool_name=tool_name,
            payload=payload or {},
            status=status,
            error=error,
        )
        self._sink.emit(event)
        return event
