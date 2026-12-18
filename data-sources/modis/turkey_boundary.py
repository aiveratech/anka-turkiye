"""Fetch and apply geoBoundaries Turkey ADM0 geometry to native MODIS points.

The source geometry is cached locally with its provider metadata. This module
performs point-in-polygon filtering only; it does not reproject or alter samples.
"""
from __future__ import annotations

import json
import hashlib
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

METADATA_URL = "https://www.geoboundaries.org/api/current/gbOpen/TUR/ADM0/"
MAX_BOUNDARY_BYTES = 20_000_000
ALLOWED_HOST = "www.geoboundaries.org"
CACHE_MAX_AGE = timedelta(days=30)


class BoundaryError(RuntimeError):
    """Raised when the official boundary source cannot be safely loaded."""


def _read_url(url: str, *, limit: int) -> bytes:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != ALLOWED_HOST
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise BoundaryError("Boundary source URL is not an approved geoBoundaries HTTPS URL")
    request = Request(url, headers={"User-Agent": "ANKA-Turkey/1.0", "Accept": "application/json, application/geo+json"})
    try:
        with urlopen(request, timeout=30) as response:
            data = response.read(limit + 1)
    except Exception as exc:
        raise BoundaryError("Unable to retrieve geoBoundaries source data") from exc
    if len(data) > limit:
        raise BoundaryError("geoBoundaries response exceeds the configured size limit")
    return data


def load_turkey_boundary(cache_dir: str | Path) -> tuple[dict, dict]:
    """Load cached ADM0 GeoJSON or retrieve current geoBoundaries gbOpen metadata."""
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    geometry_path = cache / "geoBoundaries-TUR-ADM0_simplified.geojson"
    metadata_path = cache / "geoBoundaries-TUR-ADM0.metadata.json"
    if geometry_path.is_file() and metadata_path.is_file():
        try:
            cache_record = json.loads(metadata_path.read_text(encoding="utf-8"))
            metadata = cache_record["source_metadata"]
            geometry_bytes = geometry_path.read_bytes()
            expected_hash = cache_record["geometry_sha256"]
            cached_at = datetime.fromisoformat(cache_record["cached_at"])
            if cached_at.tzinfo is None:
                raise BoundaryError("Boundary cache timestamp must include a timezone")
            now = datetime.now(timezone.utc)
            normalized_cached_at = cached_at.astimezone(timezone.utc)
            if normalized_cached_at > now:
                raise BoundaryError("Boundary cache timestamp is in the future")
            if now - normalized_cached_at > CACHE_MAX_AGE:
                raise BoundaryError("Boundary cache is older than the allowed freshness window")
            if hashlib.sha256(geometry_bytes).hexdigest() != expected_hash:
                raise BoundaryError("Boundary cache checksum mismatch")
            geometry = json.loads(geometry_bytes.decode("utf-8"))
            _validate_boundary(geometry, metadata)
            return geometry, _provenance(metadata, expected_hash, cached_at)
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, BoundaryError):
            geometry_path.unlink(missing_ok=True)
            metadata_path.unlink(missing_ok=True)

    try:
        metadata = json.loads(_read_url(METADATA_URL, limit=1_000_000).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BoundaryError("geoBoundaries metadata response is invalid JSON") from exc
    if not isinstance(metadata, dict) or metadata.get("boundaryISO") != "TUR" or metadata.get("boundaryType") != "ADM0":
        raise BoundaryError("geoBoundaries metadata is not Turkey ADM0")
    download_url = metadata.get("simplifiedGeometryGeoJSON")
    if not isinstance(download_url, str):
        raise BoundaryError("geoBoundaries metadata has no simplified GeoJSON URL")
    parsed = urlsplit(download_url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != ALLOWED_HOST
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
        or not parsed.path.startswith("/data/snapshots/")
    ):
        raise BoundaryError("geoBoundaries geometry URL is not an approved snapshot URL")
    try:
        geometry = json.loads(_read_url(download_url, limit=MAX_BOUNDARY_BYTES).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BoundaryError("geoBoundaries geometry is invalid JSON") from exc
    _validate_boundary(geometry, metadata)
    geometry_bytes = json.dumps(geometry, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    geometry_hash = hashlib.sha256(geometry_bytes).hexdigest()
    cached_at = datetime.now(timezone.utc)
    geometry_path.write_bytes(geometry_bytes)
    metadata_path.write_text(json.dumps({
        "source_metadata": metadata,
        "geometry_sha256": geometry_hash,
        "cached_at": cached_at.isoformat(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return geometry, _provenance(metadata, geometry_hash, cached_at)


def _provenance(metadata: dict, geometry_hash: str, cached_at: datetime) -> dict:
    return {
        "geometry_sha256": geometry_hash,
        "cached_at": cached_at.isoformat(),
        "cache_max_age_days": int(CACHE_MAX_AGE.total_seconds() // 86400),
        "type": "administrative_boundary",
        "provider": "geoBoundaries",
        "release_type": "gbOpen",
        "country_iso3": metadata.get("boundaryISO"),
        "administrative_level": metadata.get("boundaryType"),
        "boundary_id": metadata.get("boundaryID"),
        "boundary_name": metadata.get("boundaryName"),
        "boundary_year": metadata.get("boundaryYearRepresented"),
        "build_date": metadata.get("buildDate"),
        "source": metadata.get("boundarySource"),
        "source_url": metadata.get("boundarySourceURL"),
        "license": metadata.get("boundaryLicense"),
        "license_source": metadata.get("licenseSource"),
        "metadata_url": METADATA_URL,
        "geometry_url": metadata.get("simplifiedGeometryGeoJSON"),
    }


def _validate_boundary(geojson: dict, metadata: dict) -> None:
    if not isinstance(geojson, dict) or geojson.get("type") != "FeatureCollection":
        raise BoundaryError("Turkey ADM0 boundary must be a GeoJSON FeatureCollection")
    features = geojson.get("features")
    if not isinstance(features, list) or not features:
        raise BoundaryError("Turkey ADM0 boundary contains no features")
    if metadata.get("boundaryISO") != "TUR" or metadata.get("boundaryType") != "ADM0":
        raise BoundaryError("Boundary metadata does not identify Turkey ADM0")
    polygons = [
        polygon
        for feature in features if isinstance(feature, dict)
        for polygon in _polygon_parts(
            (feature.get("geometry") or {}).get("type"),
            (feature.get("geometry") or {}).get("coordinates"),
        )
    ]
    if not polygons:
        raise BoundaryError("Turkey ADM0 boundary has no supported polygon geometry")
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise BoundaryError("Boundary polygon must contain an outer ring")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4:
                raise BoundaryError("Boundary rings must contain at least four positions")
            positions = []
            for position in ring:
                if not isinstance(position, (list, tuple)) or len(position) < 2:
                    raise BoundaryError("Boundary positions must contain longitude and latitude")
                try:
                    longitude, latitude = float(position[0]), float(position[1])
                except (TypeError, ValueError, OverflowError) as exc:
                    raise BoundaryError("Boundary coordinates must be numeric") from exc
                if (
                    not math.isfinite(longitude)
                    or not math.isfinite(latitude)
                    or not -180 <= longitude <= 180
                    or not -90 <= latitude <= 90
                ):
                    raise BoundaryError("Boundary coordinates are outside valid WGS84 ranges")
                positions.append((longitude, latitude))
            if positions[0] != positions[-1]:
                raise BoundaryError("Boundary rings must be closed")


def _polygon_parts(kind, coordinates):
    if kind == "Polygon" and isinstance(coordinates, list):
        return [coordinates]
    if kind == "MultiPolygon" and isinstance(coordinates, list):
        return coordinates
    return []


def _point_on_segment(x, y, a, b) -> bool:
    ax, ay = float(a[0]), float(a[1])
    bx, by = float(b[0]), float(b[1])
    cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax)
    if abs(cross) > 1e-10:
        return False
    return min(ax, bx) - 1e-10 <= x <= max(ax, bx) + 1e-10 and min(ay, by) - 1e-10 <= y <= max(ay, by) + 1e-10


def _inside_ring(longitude: float, latitude: float, ring: list) -> bool:
    inside = False
    if not isinstance(ring, list) or len(ring) < 4:
        return False
    previous = ring[-1]
    for current in ring:
        if _point_on_segment(longitude, latitude, previous, current):
            return True
        x1, y1 = float(previous[0]), float(previous[1])
        x2, y2 = float(current[0]), float(current[1])
        if (y1 > latitude) != (y2 > latitude):
            crossing_x = (x2 - x1) * (latitude - y1) / (y2 - y1) + x1
            if longitude < crossing_x:
                inside = not inside
        previous = current
    return inside


def point_in_turkey(longitude: float, latitude: float, geojson: dict) -> bool:
    """Return whether a CRS84 point lies in the ADM0 polygon, excluding holes."""
    for feature in geojson.get("features", []):
        geometry = feature.get("geometry") or {}
        for polygon in _polygon_parts(geometry.get("type"), geometry.get("coordinates")):
            if not polygon or not _inside_ring(longitude, latitude, polygon[0]):
                continue
            if not any(_inside_ring(longitude, latitude, hole) for hole in polygon[1:]):
                return True
    return False
