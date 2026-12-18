"""Run one bounded NASA LAADS MOD35_L2 granule through ANKA conversion and ingestion.

This is an operator-invoked CLI. It does not schedule jobs or download archive batches.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from laads_client import LaadsError, discover_granules, download_granule
from modis_hdf4 import ModisHdfError, convert_hdf4_to_geojson


MAX_API_FEATURES = 10_000  # Keep in sync with POST /sources/modis/granules/ingest\n\n\nclass PipelineError(RuntimeError):
    """Raised when a single-granule pipeline stage fails."""


def _validate_api_url(value: str) -> str:
    parsed = urlsplit(value)
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in local_hosts
    ):
        raise PipelineError("API URL must use HTTPS (HTTP is allowed only for localhost)")
    if not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise PipelineError("Invalid ANKA API base URL")
    if parsed.query:
        raise PipelineError("ANKA API base URL must not contain a query string")
    return value.rstrip("/")


def clip_geojson_to_turkey(payload: dict) -> dict:
    """Keep native-swath sample points inside the LAADS Turkey discovery bbox."""
    features = payload.get("features")
    if not isinstance(features, list):
        raise PipelineError("Converted GeoJSON has no feature list")
    west, south, east, north = 25.0, 35.0, 45.0, 43.0
    selected = []
    for feature in features:
        try:
            coordinates = feature["geometry"]["coordinates"]
            longitude, latitude = float(coordinates[0]), float(coordinates[1])
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise PipelineError("Converted GeoJSON contains invalid point coordinates") from exc
        if west <= longitude <= east and south <= latitude <= north:
            selected.append(feature)
    if not selected:
        raise PipelineError("No MODIS sample points fall inside the Turkey discovery bounding box")
    result = dict(payload)
    result["features"] = selected
    metadata = dict(payload.get("metadata") or {})
    metadata["source_feature_count"] = len(features)
    metadata["feature_count"] = len(selected)
    metadata["spatial_subset"] = {
        "type": "bounding_box",
        "name": "Turkey discovery area",
        "west": west,
        "south": south,
        "east": east,
        "north": north,
        "coordinate_reference_system": "OGC:CRS84",
    }
    result["metadata"] = metadata
    return result


def post_geojson(api_url: str, geojson_path: str | Path, *, timeout: int = 120) -> dict:
    """Submit one converted GeoJSON file to the existing MODIS granule endpoint."""
    base = _validate_api_url(api_url)
    path = Path(geojson_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineError("Unable to read converted GeoJSON") from exc
    metadata = payload.get("metadata") if isinstance(payload, dict) else None
    if not isinstance(metadata, dict) or not metadata.get("source_sha256"):
        raise PipelineError("Converted GeoJSON is missing source checksum provenance")
    features = payload.get("features")\n    if not isinstance(features, list) or not features:\n        raise PipelineError("Converted GeoJSON has no feature list")\n    if len(features) > MAX_API_FEATURES:\n        raise PipelineError(\n            f"Granule has {len(features)} features; ANKA API currently accepts at most {MAX_API_FEATURES}. " \n            "No upload was attempted; spatially bounded ingestion is required."\n        )\n    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        base + "/sources/modis/granules/ingest",
        data=body,
        headers={"Content-Type": "application/geo+json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        # Do not print response bodies that could contain deployment-specific details.
        raise PipelineError(f"ANKA ingestion endpoint returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise PipelineError("ANKA ingestion request failed") from exc
    if not isinstance(result, dict) or not isinstance(result.get("data"), dict):
        raise PipelineError("ANKA returned an unexpected ingestion response")
    return result


def run_one_granule(
    start_date: str,
    end_date: str,
    *,
    token: str,
    output_dir: str | Path,
    api_url: str | None,
    max_bytes: int = 1_000_000_000,
) -> dict:
    """Discover, download, convert, checksum and optionally ingest exactly one granule."""
    granules = discover_granules(
        start_date, end_date, token=token, max_results=1
    )
    if not granules:
        return {"status": "no_granules", "discovered": 0}
    granule = granules[0]
    root = Path(output_dir)
    raw_dir = root / "raw"
    processed_dir = root / "processed"
    raw_path = download_granule(
        granule, raw_dir, token=token, max_bytes=max_bytes
    )
    geojson_path = processed_dir / (raw_path.stem + ".geojson")
    conversion = convert_hdf4_to_geojson(raw_path, geojson_path)\n    converted_payload = json.loads(geojson_path.read_text(encoding="utf-8"))\n    clipped_payload = clip_geojson_to_turkey(converted_payload)\n    geojson_path.write_text(json.dumps(clipped_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    result = {
        "status": "converted",
        "granule_id": conversion["metadata"]["granule_id"],
        "source_file": raw_path.name,
        "source_sha256": conversion["metadata"]["source_sha256"],
        "feature_count": len(clipped_payload["features"]),\n        "source_feature_count": clipped_payload["metadata"]["source_feature_count"],\n        "spatial_subset": clipped_payload["metadata"]["spatial_subset"],
        "raw_file": str(raw_path),
        "geojson_file": str(geojson_path),
        "quality_status": conversion["metadata"]["quality_status"],
        "reprojected": conversion["metadata"]["reprojected"],
        "gibs_aligned": conversion["metadata"]["gibs_aligned"],
    }
    if api_url:
        response = post_geojson(api_url, geojson_path)
        result["status"] = "ingested"
        result["api_result"] = response["data"]
        result["request_id"] = response.get("request_id")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one bounded Terra MODIS MOD35_L2 granule through ANKA."
    )
    parser.add_argument("--start", required=True, help="UTC start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="UTC end date YYYY-MM-DD")
    parser.add_argument("--output-dir", default="data/modis")
    parser.add_argument("--api-url", help="ANKA API base URL; omit to convert without ingesting")
    parser.add_argument("--max-bytes", type=int, default=1_000_000_000)
    args = parser.parse_args(argv)
    token = os.getenv("ANKA_LAADS_TOKEN")
    if not token:
        print("ANKA MODIS pipeline error: set ANKA_LAADS_TOKEN in the local environment", file=sys.stderr)
        return 2
    try:
        result = run_one_granule(
            args.start, args.end, token=token, output_dir=args.output_dir,
            api_url=args.api_url, max_bytes=args.max_bytes,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (LaadsError, ModisHdfError, PipelineError, OSError, ValueError) as exc:
        print(f"ANKA MODIS pipeline error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
