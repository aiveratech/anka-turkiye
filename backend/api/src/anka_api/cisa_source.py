"""Cached client for the public CISA Known Exploited Vulnerabilities catalog."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

import httpx


CISA_KEV_FEED_URL = (
    "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
)
CACHE_TTL_SECONDS = 900
_REQUEST_TIMEOUT_SECONDS = 15.0

_cache: dict[str, Any] | None = None
_cache_expires_at = 0.0
_cache_lock = asyncio.Lock()


class CisaKevSourceError(RuntimeError):
    """Raised when the upstream CISA catalog cannot be retrieved or validated."""


async def get_kev_catalog() -> dict[str, Any]:
    """Fetch and cache the CISA KEV JSON catalog for 15 minutes."""
    global _cache, _cache_expires_at

    now = time.monotonic()
    if _cache is not None and now < _cache_expires_at:
        return _cache

    async with _cache_lock:
        now = time.monotonic()
        if _cache is not None and now < _cache_expires_at:
            return _cache

        try:
            async with httpx.AsyncClient(
                timeout=_REQUEST_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers={"Accept": "application/json", "User-Agent": "ANKA-Turkiye/0.1"},
            ) as client:
                response = await client.get(CISA_KEV_FEED_URL)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise CisaKevSourceError("CISA KEV feed request failed") from error

        if not isinstance(payload, dict):
            raise CisaKevSourceError("CISA KEV feed has an invalid document shape")
        vulnerabilities = payload.get("vulnerabilities")
        if not isinstance(vulnerabilities, list):
            raise CisaKevSourceError("CISA KEV feed has no vulnerabilities list")
        if any(
            not isinstance(item, dict) or not isinstance(item.get("cveID"), str)
            for item in vulnerabilities
        ):
            raise CisaKevSourceError("CISA KEV feed contains an invalid vulnerability entry")

        _cache = {
            "catalogVersion": payload.get("catalogVersion"),
            "dateReleased": payload.get("dateReleased"),
            "count": payload.get("count", len(vulnerabilities)),
            "vulnerabilities": vulnerabilities,
            "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        _cache_expires_at = time.monotonic() + CACHE_TTL_SECONDS
        return _cache


def clear_kev_cache() -> None:
    """Clear cached catalog data; intended for deterministic tests."""
    global _cache, _cache_expires_at
    _cache = None
    _cache_expires_at = 0.0
