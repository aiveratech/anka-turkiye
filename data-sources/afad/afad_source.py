"""AFAD Earthquake Web Service adapter.

Official service documentation: https://deprem.afad.gov.tr/event-service
The adapter requests JSON and preserves AFAD's source event identifier.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx

AFAD_ENDPOINT = (
    "https://servisnet.afad.gov.tr/apigateway/deprem/apiv2/event/filter"
)
AFAD_SOURCE = {
    "source_id": "afad-earthquake",
    "display_name": "AFAD Deprem Dairesi Başkanlığı",
    "license_ref": "AFAD kullanım koşulları / atıf gereklilikleri; doğrulanmış lisans kaydı bekleniyor",
    "attribution": "Kaynak: T.C. İçişleri Bakanlığı AFAD, Deprem Dairesi Başkanlığı",
    "terms_url": "https://deprem.afad.gov.tr/event-service",
}


class AfadSourceError(RuntimeError):
    """Raised when the AFAD response is unavailable or malformed."""


def _number(value: Any, field: str, *, optional: bool = False) -> float | None:
    if value is None or value == "":
        if optional:
            return None
        raise AfadSourceError(f"AFAD field '{field}' is missing")
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise AfadSourceError(f"AFAD field '{field}' is not numeric") from error
    if result != result or result in (float("inf"), float("-inf")):
        raise AfadSourceError(f"AFAD field '{field}' must be finite")
    return result


def normalize_afad_event(event: dict[str, Any]) -> dict[str, Any]:
    """Convert one AFAD event to ANKA's canonical observation payload."""
    if not isinstance(event, dict):
        raise AfadSourceError("AFAD event must be a JSON object")

    event_id = str(event.get("eventID", "")).strip()
    if not event_id:
        raise AfadSourceError("AFAD eventID is required")

    date_value = event.get("date")
    if not isinstance(date_value, str) or not date_value.strip():
        raise AfadSourceError("AFAD event date is required")
    try:
        observed_at = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
    except ValueError as error:
        raise AfadSourceError("AFAD event date is not valid ISO-8601") from error
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        # AFAD documents event dates as UTC. Explicitly attach UTC to its
        # documented naive ISO representation rather than guessing local time.
        observed_at = observed_at.replace(tzinfo=timezone.utc)

    latitude = _number(event.get("latitude"), "latitude")
    longitude = _number(event.get("longitude"), "longitude")
    depth = _number(event.get("depth"), "depth", optional=True)
    magnitude = _number(event.get("magnitude"), "magnitude")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise AfadSourceError("AFAD coordinates are outside WGS84 bounds")

    location = event.get("location") or ""
    province = event.get("province") or ""
    district = event.get("district") or ""

    return {
        "record_id": event_id,
        "observed_at": observed_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "measurement_type": "earthquake",
        "value": {
            "magnitude": magnitude,
            "magnitude_type": event.get("type"),
            "depth_km": depth,
            "location": location,
            "province": province,
            "district": district,
            "rms": _number(event.get("rms"), "rms", optional=True),
            "is_event_update": bool(event.get("isEventUpdate", False)),
        },
        "unit": None,
        "longitude": longitude,
        "latitude": latitude,
        # Provider publication is not independent verification.
        "quality": "unverified",
    }


class AfadEarthquakeClient:
    def __init__(
        self,
        *,
        endpoint: str = AFAD_ENDPOINT,
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        parsed = urlparse(endpoint)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("AFAD endpoint must use HTTPS")
        if not 1 <= timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 1 and 60")
        self.endpoint = endpoint
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    async def fetch_latest(self, *, limit: int = 100, min_magnitude: float | None = None) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        params: dict[str, Any] = {"limit": limit, "orderby": "timedesc", "format": "json"}
        if min_magnitude is not None:
            if not 0 <= min_magnitude <= 10:
                raise ValueError("min_magnitude must be between 0 and 10")
            params["minmag"] = min_magnitude

        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            transport=self.transport,
            follow_redirects=True,
        ) as client:
            try:
                response = await client.get(self.endpoint, params=params)
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as error:
                raise AfadSourceError("AFAD service request failed") from error

        if not isinstance(payload, list):
            raise AfadSourceError("AFAD response must be a JSON array")
        return [normalize_afad_event(item) for item in payload]
