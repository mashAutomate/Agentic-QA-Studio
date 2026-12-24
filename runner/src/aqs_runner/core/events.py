"""Structured events (names from observability/event-catalog.md), one JSON object per event.

Every event carries a timestamp and the tour's correlation ID. Callers pass only non-sensitive
fields: never secret values, passwords or typed text.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path


class EventLog:
    def __init__(self, correlation_id: str | None = None, file: str | Path | None = None) -> None:
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self.file = Path(file) if file else None
        self.events: list[dict] = []

    def emit(self, event: str, **fields) -> dict:
        record = {
            "event": event,
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "correlationId": self.correlation_id,
            **fields,
        }
        self.events.append(record)
        if self.file is not None:
            with self.file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record) + "\n")
        return record
