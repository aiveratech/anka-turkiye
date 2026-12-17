"""Timezone-safe timeline and freshness helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, TypeVar


def _utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class TemporalEvent:
    event_id: str
    observed_at: datetime
    category: str
    source_id: str

    def __post_init__(self) -> None:
        for field in ("event_id", "category", "source_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))


@dataclass(frozen=True, slots=True)
class TemporalWindow:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        start = _utc(self.start, "start")
        end = _utc(self.end, "end")
        if start > end:
            raise ValueError("window start must not be after end")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    def contains(self, timestamp: datetime) -> bool:
        value = _utc(timestamp, "timestamp")
        return self.start <= value <= self.end


T = TypeVar("T", bound=TemporalEvent)


def sort_events(events: Iterable[T]) -> list[T]:
    """Return events in ascending observed-time order; input is not mutated."""
    return sorted(events, key=lambda event: event.observed_at)


def events_in_window(
    events: Iterable[T],
    window: TemporalWindow,
) -> list[T]:
    """Select events within an inclusive UTC time window."""
    return sort_events(event for event in events if window.contains(event.observed_at))


def stale_after(
    observed_at: datetime,
    *,
    now: datetime,
    max_age: timedelta,
) -> bool:
    """Return whether an observation is older than max_age.

    Future timestamps are not classified as stale by this helper; callers
    should flag clock skew separately if required.
    """
    observed = _utc(observed_at, "observed_at")
    current = _utc(now, "now")
    if max_age < timedelta(0):
        raise ValueError("max_age must not be negative")
    return current - observed > max_age
