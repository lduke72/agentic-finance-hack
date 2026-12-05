"""Mongo-backed EventSink, persisting to the `execution_events` collection via
backend/db.py (the teammate's Atlas connection). Same interface as
InMemoryEventSink -- swap freely, or combine both via CompositeEventSink
(events.py) to get live SSE and persistence at once.
"""

from __future__ import annotations

from backend.db import get_db
from backend.schemas import Event


class MongoEventSink:
    def __init__(self, collection_name: str = "execution_events") -> None:
        self._collection = get_db()[collection_name]

    def emit(self, event: Event) -> None:
        self._collection.insert_one(event.model_dump(mode="json"))
