"""Data provenance validation primitives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


def _aware_utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class Provenance:
    source_id: str
    license_ref: str
    attribution: str
    collected_at: datetime
    record_id: str

    def __post_init__(self) -> None:
        for field in ("source_id", "license_ref", "attribution", "record_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")
        object.__setattr__(self, "collected_at", _aware_utc(self.collected_at, "collected_at"))


def validate_provenance(value: Provenance) -> Provenance:
    """Validate required source attribution and return the immutable record."""
    if not isinstance(value, Provenance):
        raise TypeError("value must be a Provenance instance")
    return value
