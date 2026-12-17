"""Validation and normalization of provider observations."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from math import isfinite
from typing import Any, Mapping

from .models import DataQuality, Observation, SourceMetadata


class DataValidationError(ValueError):
    """Raised when a provider payload cannot become a canonical observation."""


def _parse_datetime(value: Any, field: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise DataValidationError(f"{field} must be an ISO-8601 timestamp") from error
    else:
        raise DataValidationError(f"{field} must be an ISO-8601 timestamp")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DataValidationError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def normalize_observation(
    payload: Mapping[str, Any],
    source: SourceMetadata,
    *,
    ingested_at: datetime,
) -> Observation:
    """Convert a provider mapping into ANKA's canonical observation contract.

    Expected keys: observed_at, measurement_type, value; optional keys:
    record_id, unit, longitude, latitude, quality.
    """
    if not isinstance(payload, Mapping):
        raise DataValidationError("payload must be an object")

    measurement_type = payload.get("measurement_type")
    if not isinstance(measurement_type, str) or not measurement_type.strip():
        raise DataValidationError("measurement_type must be a non-empty string")

    if "value" not in payload:
        raise DataValidationError("value is required")
    value = payload["value"]
    if isinstance(value, float) and not isfinite(value):
        raise DataValidationError("numeric value must be finite")
    if not isinstance(value, (int, float, str, bool, dict)):
        raise DataValidationError("value must be a JSON scalar or object")
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise DataValidationError("value must contain only finite JSON-compatible data") from error

    longitude = payload.get("longitude")
    latitude = payload.get("latitude")
    if (longitude is None) != (latitude is None):
        raise DataValidationError("longitude and latitude must be provided together")
    if longitude is not None:
        try:
            longitude, latitude = float(longitude), float(latitude)
        except (TypeError, ValueError) as error:
            raise DataValidationError("coordinates must be numeric") from error
        if not isfinite(longitude) or not -180 <= longitude <= 180:
            raise DataValidationError("longitude must be between -180 and 180")
        if not isfinite(latitude) or not -90 <= latitude <= 90:
            raise DataValidationError("latitude must be between -90 and 90")

    unit = payload.get("unit")
    if unit is not None and (not isinstance(unit, str) or not unit.strip()):
        raise DataValidationError("unit must be a non-empty string when provided")

    record_id = payload.get("record_id")
    if record_id is not None:
        record_id = str(record_id).strip()
        if not record_id:
            raise DataValidationError("record_id must not be blank")

    try:
        quality = DataQuality(payload.get("quality", DataQuality.UNVERIFIED))
    except ValueError as error:
        raise DataValidationError("quality is not a supported ANKA quality state") from error

    return Observation(
        source_id=source.source_id,
        source_record_id=record_id,
        observed_at=_parse_datetime(payload.get("observed_at"), "observed_at"),
        ingested_at=_parse_datetime(ingested_at, "ingested_at"),
        measurement_type=measurement_type.strip(),
        value=value,
        unit=unit.strip() if unit else None,
        longitude=longitude,
        latitude=latitude,
        quality=quality,
        license_ref=source.license_ref,
    )
