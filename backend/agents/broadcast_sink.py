"""EventSink that also fans events out to live SSE subscribers.

Keeps everything InMemoryEventSink already does (a running `events` list)
and additionally pushes each event onto every subscriber's asyncio.Queue,
for backend/main.py's /events/stream endpoint.

`emit` must be safe to call from a worker thread: a live PaymentsAgent run
(backend/orchestrator.py via main.py's /live/run) runs inside
`asyncio.to_thread(...)` so the event loop stays free to actually serve SSE
while the agent is mid-task, rather than blocking it for the whole run.
asyncio.Queue.put_nowait is not cross-thread safe, so `bind_loop` captures
the running loop at FastAPI startup and `emit` schedules the put via
`call_soon_threadsafe` whenever a loop is bound; it falls back to a direct
put_nowait before that (e.g. in tests, with no loop running at all).
"""

from __future__ import annotations

import asyncio
from typing import Optional

from backend.schemas import Event


class BroadcastEventSink:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self._subscribers: list[asyncio.Queue] = []
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def emit(self, event: Event) -> None:
        self.events.append(event)
        for queue in self._subscribers:
            if self._loop is not None:
                self._loop.call_soon_threadsafe(queue.put_nowait, event)
            else:
                queue.put_nowait(event)

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)
