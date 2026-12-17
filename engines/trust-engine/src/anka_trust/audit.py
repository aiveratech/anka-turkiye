"""Append-only in-memory audit log primitives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from threading import RLock


@dataclass(frozen=True, slots=True)
class AuditEvent:
    actor_id: str
    action: str
    resource_id: str
    occurred_at: datetime
    outcome: str

    def __post_init__(self) -> None:
        for field in ("actor_id", "action", "resource_id", "outcome"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")
        if self.outcome not in {"allow", "deny", "success", "failure"}:
            raise ValueError("outcome must be allow, deny, success, or failure")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("occurred_at must be timezone-aware")
        object.__setattr__(self, "occurred_at", self.occurred_at.astimezone(timezone.utc))


class AuditLog:
    """Thread-safe append-only process-local log; not durable storage."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._lock = RLock()

    def append(self, event: AuditEvent) -> None:
        if not isinstance(event, AuditEvent):
            raise TypeError("event must be an AuditEvent")
        with self._lock:
            self._events.append(event)

    def snapshot(self) -> tuple[AuditEvent, ...]:
        with self._lock:
            return tuple(self._events)
