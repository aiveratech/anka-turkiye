"""Canonical data contracts shared by ANKA data-source adapters."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


class DataQuality(StrEnum):
    """Quality state assigned by validation and source health checks."""

    VERIFIED = "verified"
    PARTIAL = "partial"
    UNVERIFIED = "unverified"
    STALE = "stale"


@dataclass(frozen=True, slots=True)
class SourceMetadata:
    source_id: str
    display_name: str
    license_ref: str
    attribution: str
    terms_url: str | None = None

    def __post_init__(self) -> None:
        for field_name in ("source_id", "display_name", "license_ref", "attribution"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")


@dataclass(frozen=True, slots=True)
class Observation:
    source_id: str
    source_record_id: str | None
    observed_at: datetime
    ingested_at: datetime
    measurement_type: str
    value: float | str | bool
    unit: str | None
    longitude: float | None
    latitude: float | None
    quality: DataQuality
    license_ref: str

    def to_dict(self) -> dict[str, Any]:
        def iso(value: datetime) -> str:
            return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

        return {
            "source_id": self.source_id,
            "source_record_id": self.source_record_id,
            "observed_at": iso(self.observed_at),
            "ingested_at": iso(self.ingested_at),
            "measurement_type": self.measurement_type,
            "value": self.value,
            "unit": self.unit,
            "geometry": (
                {"type": "Point", "coordinates": [self.longitude, self.latitude]}
                if self.longitude is not None and self.latitude is not None
                else None
            ),
            "quality": self.quality.value,
            "license_ref": self.license_ref,
        }
