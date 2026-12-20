"""FastAPI application exposing ANKA observation APIs."""

from __future__ import annotations

import hmac
import json
import logging
import math
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

import asyncpg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from anka_data.models import DataQuality, Observation, SourceMetadata
from anka_data.fusion import FusionError, correlate_observations
from anka_data.normalize import DataValidationError, normalize_observation
from anka_data.adapters import MODIS_METADATA, adapt_modis_geojson
from anka_data.quality import assess_observations_quality
from anka_api.database import ObservationRepository
from afad_source import AFAD_SOURCE, AfadEarthquakeClient, AfadSourceError
from anka_api.cisa_source import CisaKevSourceError, get_kev_catalog


logger = logging.getLogger(__name__)

_observations: list[dict] = []
_source_granules: dict[tuple[str, str], dict] = {}
_ingestion_runs: list[dict] = []
_lock = RLock()


def _store_memory_observation(observation: dict) -> dict:
    """Keep the in-memory prototype idempotent for source records."""
    source_id = observation.get("source_id")
    record_id = observation.get("source_record_id")
    with _lock:
        if record_id:
            for index, existing in enumerate(_observations):
                if existing.get("source_id") == source_id and existing.get("source_record_id") == record_id:
                    _observations[index] = observation
                    return observation
        _observations.append(observation)
    return observation


def _parse_observed_at(value: str | datetime) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _serialize_observation(item: dict) -> dict:
    result = dict(item)
    if isinstance(result.get("value"), str):
        result["value"] = json.loads(result["value"])
    if result.get("longitude") is not None:
        result["geometry"] = {
            "type": "Point",
            "coordinates": [result.pop("longitude"), result.pop("latitude")],
        }
    elif "geometry" not in result:
        result["geometry"] = None
    for key in ("observed_at", "ingested_at", "latest_observed_at"):
        value = result.get(key)
        if isinstance(value, datetime):
            result[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return result


def _memory_earthquake_rows(
    *,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    province: str | None = None,
    min_magnitude: float | None = None,
    max_magnitude: float | None = None,
    location_query: str | None = None,
    min_depth_km: float | None = None,
    max_depth_km: float | None = None,
) -> list[dict]:
    with _lock:
        rows = [dict(item) for item in _observations]
    filtered = []
    for item in rows:
        if item.get("measurement_type") != "earthquake":
            continue
        observed = _parse_observed_at(item["observed_at"])
        value = item.get("value") if isinstance(item.get("value"), dict) else {}
        if observed_from and observed < observed_from:
            continue
        if observed_to and observed > observed_to:
            continue
        if province and str(value.get("province", "")).casefold() != province.casefold():
            continue
        if location_query:
            searchable = " ".join(str(value.get(key, "")) for key in ("province", "district", "location"))
            if location_query.casefold() not in searchable.casefold():
                continue
        try:
            magnitude = float(value["magnitude"])
        except (KeyError, TypeError, ValueError):
            magnitude = None
        if min_magnitude is not None and (magnitude is None or magnitude < min_magnitude):
            continue
        if max_magnitude is not None and (magnitude is None or magnitude > max_magnitude):
            continue
        if min_depth_km is not None or max_depth_km is not None:
            if value.get("depth_km") is not None:
                try:
                    depth = float(value["depth_km"])
                except (TypeError, ValueError):
                    continue
                if min_depth_km is not None and depth < min_depth_km:
                    continue
                if max_depth_km is not None and depth > max_depth_km:
                    continue
        filtered.append(item)
    return filtered


def _validate_date_range(observed_from: datetime | None, observed_to: datetime | None) -> None:
    for value in (observed_from, observed_to):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(status_code=422, detail="date filters must include a timezone")
    if observed_from and observed_to and observed_from > observed_to:
        raise HTTPException(status_code=422, detail="from date must be before or equal to to date")


@asynccontextmanager
async def lifespan(application: FastAPI):
    database_url = os.getenv("DATABASE_URL")
    application.state.repository = None
    application.state.database_status = "not_configured"
    if database_url:
        try:
            pool = await asyncpg.create_pool(database_url, min_size=1, max_size=10)
            application.state.pool = pool
            application.state.repository = ObservationRepository(pool)
            application.state.database_status = "connected"
        except Exception:
            # Keep liveness available, but expose the failed database dependency.
            application.state.database_status = "unavailable"
    try:
        yield
    finally:
        pool = getattr(application.state, "pool", None)
        if pool is not None:
            await pool.close()


app = FastAPI(
    title="ANKA Türkiye API",
    version="0.4.0",
    description="Source-aware geospatial observation API prototype.",
    lifespan=lifespan,
)

# Public dashboard access is read-only. Keep browser origins explicitly allowlisted.
_allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ANKA_CORS_ORIGINS", "https://anka-dashboard.onrender.com"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Accept", "Content-Type", "X-Request-ID"],
)


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=200)
    license_ref: str = Field(min_length=1, max_length=500)
    attribution: str = Field(min_length=1, max_length=500)
    terms_url: str | None = Field(default=None, max_length=2000)


class ObservationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: SourceInput
    record_id: str | None = Field(default=None, max_length=256)
    observed_at: str
    measurement_type: str = Field(min_length=1, max_length=128)
    value: float | int | str | bool | dict
    unit: str | None = Field(default=None, max_length=64)
    longitude: float | None = None
    latitude: float | None = None
    quality: str = "unverified"


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "data": None,
            "error": {"code": "http_error", "message": str(exc.detail)},
            "request_id": getattr(request.state, "request_id", "unknown"),
        },
    )


@app.get("/health")
async def health(request: Request):
    repository = getattr(request.app.state, "repository", None)
    database_status = getattr(request.app.state, "database_status", "not_configured")
    if repository is not None:
        try:
            async with request.app.state.pool.acquire() as connection:
                await connection.fetchval("SELECT 1")
            database_status = "connected"
        except Exception:
            database_status = "unavailable"
    status = "healthy" if database_status == "connected" else "degraded"
    return {
        "status": status,
        "service": "anka-backend-api",
        "version": app.version,
        "database": database_status,
        "database_configured": database_status != "not_configured",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


@app.get("/ready")
async def readiness(request: Request):
    """Return 503 until the configured PostGIS database is reachable."""
    repository = getattr(request.app.state, "repository", None)
    if repository is None:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "service": "anka-backend-api",
                "database": getattr(request.app.state, "database_status", "not_configured"),
                "request_id": request.state.request_id,
            },
        )
    try:
        async with request.app.state.pool.acquire() as connection:
            await connection.fetchval("SELECT 1")
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "service": "anka-backend-api",
                "database": "unavailable",
                "request_id": request.state.request_id,
            },
        )
    return {
        "status": "ready",
        "service": "anka-backend-api",
        "database": "connected",
        "request_id": request.state.request_id,
    }


@app.post("/observations", status_code=201)
async def create_observation(payload: ObservationInput, request: Request):
    source = SourceMetadata(**payload.source.model_dump())
    normalized_payload = payload.model_dump(exclude={"source"})
    try:
        observation = normalize_observation(
            normalized_payload, source, ingested_at=datetime.now(timezone.utc)
        )
    except (DataValidationError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    result = observation.to_dict()
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        await repository.register_source(payload.source.model_dump())
        result = await repository.insert_observation(result)
    else:
        _store_memory_observation(result)
    return {"data": _serialize_observation(result), "request_id": request.state.request_id}


@app.post("/sources/modis/granules/ingest", status_code=201)
async def ingest_modis_granule(payload: dict, request: Request):
    """Ingest a validated, already-converted MOD35_L2 native-swath GeoJSON granule."""
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list) or not features:
        raise HTTPException(status_code=422, detail="MODIS GeoJSON must contain a non-empty features list")
    if len(features) > 10000:
        raise HTTPException(status_code=413, detail="MODIS granule exceeds the 10000-feature ingestion limit")
    try:
        observations = adapt_modis_geojson(payload, ingested_at=datetime.now(timezone.utc))
    except (DataValidationError, ValueError, TypeError) as error:
        raise HTTPException(status_code=422, detail=f"invalid MODIS granule: {error}") from error

    metadata = payload.get("metadata", {})
    granule_id = metadata["granule_id"]
    source_sha256 = metadata.get("source_sha256")
    if (
        not isinstance(source_sha256, str)
        or len(source_sha256) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in source_sha256)
    ):
        raise HTTPException(status_code=422, detail="MODIS ingestion requires a valid source_sha256 for granule provenance")
    try:
        acquisition_at = datetime.strptime(
            f"{metadata['acquisition_date']}T{metadata['acquisition_time_utc']}",
            "%Y-%m-%dT%H:%M",
        ).replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail="invalid MODIS acquisition timestamp") from error
    manifest = {
        "source_id": MODIS_METADATA.source_id,
        "granule_id": granule_id,
        "source_file": metadata.get("source_file") or f"{granule_id}.hdf",
        "source_sha256": source_sha256,
        "product": metadata["product"],
        "acquisition_at": acquisition_at,
        "grid": metadata["grid"],
        "sampling": metadata.get("sampling"),
        "quality_status": metadata.get("quality_status", "unverified"),
        "feature_count": len(features),
        "conversion_metadata": {
            key: metadata[key] for key in (
                "sensor", "source_dataset", "cloud_mask_byte_index",
                "grid_resolution_km_at_nadir", "reprojected", "gibs_aligned",
                "trailing_across_swath_pixels_dropped", "source_feature_count", "spatial_subset",
            ) if key in metadata
        },
    }

    source = {
        "source_id": MODIS_METADATA.source_id,
        "display_name": MODIS_METADATA.display_name,
        "license_ref": MODIS_METADATA.license_ref,
        "attribution": MODIS_METADATA.attribution,
        "terms_url": MODIS_METADATA.terms_url,
    }
    repository = getattr(request.app.state, "repository", None)
    stored_count = 0
    if repository is not None:
        try:
            stored_count = await repository.ingest_source_granule(source, manifest, [
                observation.to_dict() for observation in observations
            ])
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
    else:
        with _lock:
            existing_manifest = _source_granules.get((manifest["source_id"], granule_id))
            if existing_manifest and existing_manifest["source_sha256"] != source_sha256:
                raise HTTPException(
                    status_code=409,
                    detail="granule identity already exists with a different source_sha256",
                )
            # Keep the prototype's in-memory write atomic with respect to other requests.
            _source_granules[(manifest["source_id"], granule_id)] = {
                **manifest,
                "ingested_at": existing_manifest.get("ingested_at") if existing_manifest else datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            }
            for observation in observations:
                _store_memory_observation(observation.to_dict())
                stored_count += 1
    return {
        "data": {
            "source_id": MODIS_METADATA.source_id,
            "granule_id": granule_id,
            "source_file": manifest["source_file"],
            "source_sha256": source_sha256,
            "feature_count": len(features),
            "stored_count": stored_count,
            "manifest_status": "recorded",
            "quality": "unverified",
            "ingestion_mode": "converted-geojson",
        },
        "request_id": request.state.request_id,
        "notice": "MODIS Cloud_Mask byte0 ham kaynak değeridir; bağımsız bilimsel doğrulama veya bulut sınıfı yorumu değildir. Bu uç nokta HDF4 dosyasını indirmez ya da dönüştürmez; dönüştürülmüş native-swath GeoJSON kabul eder.",
    }


@app.get("/sources/{source_id}/granules/{granule_id}")
async def get_source_granule(source_id: str, granule_id: str, request: Request):
    """Return the persisted source and conversion manifest for one granule."""
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        manifest = await repository.get_source_granule(source_id, granule_id)
    else:
        with _lock:
            manifest = _source_granules.get((source_id, granule_id))
    if manifest is None:
        raise HTTPException(status_code=404, detail="source granule manifest not found")
    result = dict(manifest)
    for key in ("acquisition_at", "ingested_at", "updated_at"):
        value = result.get(key)
        if isinstance(value, datetime):
            result[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(result.get("conversion_metadata"), str):
        result["conversion_metadata"] = json.loads(result["conversion_metadata"])
    return {"data": result, "request_id": request.state.request_id}


@app.get("/observations")
async def list_observations(
    request: Request,
    source_id: str | None = None,
    measurement_type: str | None = None,
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    province: str | None = Query(default=None, min_length=1, max_length=100),
    min_magnitude: float | None = Query(default=None, ge=0, le=10),
    max_magnitude: float | None = Query(default=None, ge=0, le=10),
    limit: int = Query(default=100, ge=1, le=500),
):
    _validate_date_range(observed_from, observed_to)
    if min_magnitude is not None and max_magnitude is not None and min_magnitude > max_magnitude:
        raise HTTPException(status_code=422, detail="min_magnitude must be <= max_magnitude")
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        items = await repository.list_observations(
            source_id=source_id, measurement_type=measurement_type,
            observed_from=observed_from, observed_to=observed_to, province=province,
            min_magnitude=min_magnitude, max_magnitude=max_magnitude, limit=limit,
        )
    else:
        with _lock:
            items = [dict(item) for item in _observations]
        filtered = []
        for item in items:
            if source_id and item.get("source_id") != source_id:
                continue
            if measurement_type and item.get("measurement_type") != measurement_type:
                continue
            observed = _parse_observed_at(item["observed_at"])
            if observed_from and observed < observed_from:
                continue
            if observed_to and observed > observed_to:
                continue
            is_earthquake = item.get("measurement_type") == "earthquake"
            value = item.get("value") if isinstance(item.get("value"), dict) else {}
            if province and (
                not is_earthquake
                or str(value.get("province", "")).casefold() != province.casefold()
            ):
                continue
            if min_magnitude is not None or max_magnitude is not None:
                if not is_earthquake:
                    continue
                try:
                    magnitude = float(value["magnitude"])
                except (KeyError, TypeError, ValueError):
                    continue
                if min_magnitude is not None and magnitude < min_magnitude:
                    continue
                if max_magnitude is not None and magnitude > max_magnitude:
                    continue
            filtered.append(item)
        items = sorted(
            filtered,
            key=lambda item: _parse_observed_at(item["observed_at"]),
            reverse=True,
        )[:limit]
    serialized = [_serialize_observation(item) for item in items]
    return {"data": serialized, "count": len(serialized), "request_id": request.state.request_id}


@app.get("/analytics/earthquakes/by-province")
async def earthquake_province_analytics(
    request: Request,
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
):
    _validate_date_range(observed_from, observed_to)
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        rows = await repository.earthquake_province_summary(
            observed_from=observed_from, observed_to=observed_to
        )
    else:
        grouped: dict[str, list[dict]] = {}
        for item in _memory_earthquake_rows(observed_from=observed_from, observed_to=observed_to):
            value = item.get("value") if isinstance(item.get("value"), dict) else {}
            province = str(value.get("province", "")).strip()
            if province:
                grouped.setdefault(province, []).append(item)
        rows = []
        for province, events in grouped.items():
            magnitudes, depths = [], []
            for event in events:
                value = event.get("value") or {}
                try:
                    magnitudes.append(float(value["magnitude"]))
                except (KeyError, TypeError, ValueError):
                    pass
                try:
                    depths.append(float(value["depth_km"]))
                except (KeyError, TypeError, ValueError):
                    pass
            rows.append({
                "province": province,
                "event_count": len(events),
                "max_magnitude": max(magnitudes) if magnitudes else None,
                "avg_depth_km": sum(depths) / len(depths) if depths else None,
                "latest_observed_at": max(_parse_observed_at(e["observed_at"]) for e in events),
            })
        rows.sort(key=lambda row: (-row["event_count"], row["province"]))
    return {
        "data": [_serialize_observation(row) for row in rows],
        "count": len(rows),
        "request_id": request.state.request_id,
        "notice": "Analytics cover only observations currently stored in ANKA; completeness depends on source coverage and archive ingestion.",
    }



@app.get("/analytics/earthquakes/province-comparison/timeline")
async def earthquake_province_comparison_timeline(
    request: Request,
    provinces: str = Query(..., min_length=1, max_length=500, description="Comma-separated list of up to five province names"),
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    min_magnitude: float | None = Query(default=None, ge=0, le=10),
    max_magnitude: float | None = Query(default=None, ge=0, le=10),
    min_depth_km: float | None = Query(default=None, ge=0, le=1000),
    max_depth_km: float | None = Query(default=None, ge=0, le=1000),
    location_query: str | None = Query(default=None, min_length=1, max_length=120),
):
    _validate_date_range(observed_from, observed_to)
    if min_magnitude is not None and max_magnitude is not None and min_magnitude > max_magnitude:
        raise HTTPException(status_code=422, detail="min_magnitude must be <= max_magnitude")
    if min_depth_km is not None and max_depth_km is not None and min_depth_km > max_depth_km:
        raise HTTPException(status_code=422, detail="min_depth_km must be <= max_depth_km")
    province_names = list(dict.fromkeys(name.strip() for name in provinces.split(",") if name.strip()))
    if not province_names or len(province_names) > 5 or any(len(name) > 100 for name in province_names):
        raise HTTPException(status_code=422, detail="provinces must contain 1 to 5 valid province names")
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        rows = await repository.earthquake_province_daily_comparison(
            province_names, observed_from=observed_from, observed_to=observed_to,
            min_magnitude=min_magnitude, max_magnitude=max_magnitude,
            min_depth_km=min_depth_km, max_depth_km=max_depth_km,
            location_query=location_query,
        )
    else:
        selected = {name.casefold() for name in province_names}
        grouped: dict[tuple[str, str], int] = {}
        for item in _memory_earthquake_rows(
            observed_from=observed_from, observed_to=observed_to,
            min_magnitude=min_magnitude, max_magnitude=max_magnitude,
            min_depth_km=min_depth_km, max_depth_km=max_depth_km,
            location_query=location_query,
        ):
            value = item.get("value") if isinstance(item.get("value"), dict) else {}
            province = str(value.get("province", "")).strip()
            if province.casefold() not in selected:
                continue
            try:
                magnitude = float(value["magnitude"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(magnitude):
                continue
            day = _parse_observed_at(item["observed_at"]).date().isoformat()
            key = (province, day)
            grouped[key] = grouped.get(key, 0) + 1
        rows = [
            {"province": province, "date": day, "event_count": count}
            for (province, day), count in sorted(grouped.items(), key=lambda pair: (pair[0][1], pair[0][0]))
        ]
    return {
        "data": [dict(row) for row in rows],
        "count": len(rows),
        "request_id": request.state.request_id,
        "notice": "Günlük il karşılaştırması yalnızca ANKA'da saklanan deprem kayıtlarını kapsar; eksiksiz tarihsel arşiv veya risk tahmini değildir.",
    }


@app.get("/analytics/earthquakes/province/{province}")
async def earthquake_province_detail(
    province: str,
    request: Request,
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
):
    province = province.strip()
    if not province or len(province) > 100:
        raise HTTPException(status_code=422, detail="province must contain 1 to 100 characters")
    _validate_date_range(observed_from, observed_to)
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        result = await repository.earthquake_province_detail(
            province, observed_from=observed_from, observed_to=observed_to
        )
        summary = result["summary"]
        timeline = result["timeline"]
        magnitude_distribution = result.get("magnitude_distribution", [])
    else:
        events = _memory_earthquake_rows(
            observed_from=observed_from, observed_to=observed_to, province=province
        )
        magnitudes, depths = [], []
        bands = {"<2": 0, "2–2.9": 0, "3–3.9": 0, "4–4.9": 0, "5–5.9": 0, "6+": 0}
        grouped: dict[str, list[dict]] = {}
        for event in events:
            value = event.get("value") if isinstance(event.get("value"), dict) else {}
            try:
                magnitude = float(value["magnitude"])
                magnitudes.append(magnitude)
                band = "<2" if magnitude < 2 else "2–2.9" if magnitude < 3 else "3–3.9" if magnitude < 4 else "4–4.9" if magnitude < 5 else "5–5.9" if magnitude < 6 else "6+"
                bands[band] += 1
            except (KeyError, TypeError, ValueError):
                pass
            try:
                depths.append(float(value["depth_km"]))
            except (KeyError, TypeError, ValueError):
                pass
            day = _parse_observed_at(event["observed_at"]).date().isoformat()
            grouped.setdefault(day, []).append(event)
        summary = {
            "event_count": len(events),
            "max_magnitude": max(magnitudes) if magnitudes else None,
            "avg_depth_km": sum(depths) / len(depths) if depths else None,
            "latest_observed_at": max((_parse_observed_at(e["observed_at"]) for e in events), default=None),
        }
        magnitude_distribution = [{"magnitude_band": band, "event_count": count} for band, count in bands.items() if count]
        timeline = []
        for day, day_events in sorted(grouped.items()):
            day_magnitudes = []
            for event in day_events:
                value = event.get("value") if isinstance(event.get("value"), dict) else {}
                try:
                    day_magnitudes.append(float(value["magnitude"]))
                except (KeyError, TypeError, ValueError):
                    pass
            timeline.append({"date": day, "event_count": len(day_events),
                             "max_magnitude": max(day_magnitudes) if day_magnitudes else None})
    return {
        "data": {
            "province": province,
            "summary": _serialize_observation(summary),
            "timeline": [_serialize_observation(row) for row in timeline],
            "magnitude_distribution": [dict(row) for row in magnitude_distribution],
        },
        "request_id": request.state.request_id,
        "notice": "Analiz yalnızca ANKA'da saklanan ve il bilgisi eşleşen deprem gözlemlerini kapsar; tam tarihsel arşiv veya risk tahmini değildir.",
    }


@app.get("/analytics/earthquakes/density")
async def earthquake_spatial_density(
    request: Request,
    source_id: str | None = Query(default="afad-earthquake", min_length=1, max_length=128),
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    grid_size_m: float = Query(default=10000, ge=2000, le=50000),
    location_query: str | None = Query(default=None, min_length=1, max_length=120),
    min_magnitude: float | None = Query(default=None, ge=0, le=10),
    max_magnitude: float | None = Query(default=None, ge=0, le=10),
    min_depth_km: float | None = Query(default=None, ge=0, le=1000),
    max_depth_km: float | None = Query(default=None, ge=0, le=1000),
):
    """Aggregate filtered stored earthquake coordinates into display-only equal-area metric cells."""
    _validate_date_range(observed_from, observed_to)
    if min_magnitude is not None and max_magnitude is not None and min_magnitude > max_magnitude:
        raise HTTPException(status_code=422, detail="min_magnitude must be <= max_magnitude")
    if min_depth_km is not None and max_depth_km is not None and min_depth_km > max_depth_km:
        raise HTTPException(status_code=422, detail="min_depth_km must be <= max_depth_km")
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        rows = await repository.earthquake_spatial_density(
            source_id=source_id, observed_from=observed_from,
            observed_to=observed_to, grid_size=grid_size_m,
            location_query=location_query, min_magnitude=min_magnitude,
            max_magnitude=max_magnitude, min_depth_km=min_depth_km,
            max_depth_km=max_depth_km,
        )
    else:
        cells: dict[tuple[float, float], list[dict]] = {}
        for item in _memory_earthquake_rows(
            observed_from=observed_from, observed_to=observed_to,
            location_query=location_query, min_magnitude=min_magnitude,
            max_magnitude=max_magnitude, min_depth_km=min_depth_km,
            max_depth_km=max_depth_km,
        ):
            if source_id and item.get("source_id") != source_id:
                continue
            geometry = item.get("geometry") or {}
            coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
            if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 2:
                continue
            try:
                longitude, latitude = float(coordinates[0]), float(coordinates[1])
            except (TypeError, ValueError):
                continue
            if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                continue
            # EPSG:6933 Lambert Cylindrical Equal-Area projection (standard parallel 30°).
            # This keeps cell dimensions in meters consistent across Turkey.
            import math
            earth_radius = 6378137.0
            standard_parallel_cos = math.cos(math.radians(30.0))
            x = earth_radius * math.radians(longitude)
            y = earth_radius * math.sin(math.radians(latitude)) / standard_parallel_cos
            snapped_x = round(x / grid_size_m) * grid_size_m
            snapped_y = round(y / grid_size_m) * grid_size_m
            cell_longitude = math.degrees(snapped_x / earth_radius)
            sine_latitude = snapped_y * standard_parallel_cos / earth_radius
            if not -1 <= sine_latitude <= 1:
                continue
            cell_latitude = math.degrees(math.asin(sine_latitude))
            key = (round(cell_longitude, 6), round(cell_latitude, 6))
            cells.setdefault(key, []).append(item)
        rows = []
        for (longitude, latitude), events in cells.items():
            magnitudes, depths = [], []
            for event in events:
                value = event.get("value") if isinstance(event.get("value"), dict) else {}
                try:
                    magnitudes.append(float(value["magnitude"]))
                except (KeyError, TypeError, ValueError):
                    pass
                try:
                    depths.append(float(value["depth_km"]))
                except (KeyError, TypeError, ValueError):
                    pass
            rows.append({
                "longitude": longitude, "latitude": latitude,
                "event_count": len(events),
                "max_magnitude": max(magnitudes) if magnitudes else None,
                "avg_depth_km": sum(depths) / len(depths) if depths else None,
            })
        rows.sort(key=lambda row: (-row["event_count"], row["latitude"], row["longitude"]))
    return {
        "data": rows, "count": len(rows),
        "grid_size_meters": grid_size_m, "projection": "EPSG:6933",
        "source_id": source_id,
        "request_id": request.state.request_id,
        "notice": "Yoğunluk hücreleri EPSG:6933 eş-alanlı projeksiyonda metre cinsinden gruplanır ve yalnızca ANKA'da saklanan koordinatlı deprem kayıtlarını gösterir; tehlike veya tahmin haritası değildir.",
    }


@app.get("/analytics/earthquakes/timeline")
async def earthquake_timeline(
    request: Request,
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    source_id: str | None = Query(default=None, min_length=1, max_length=128),
):
    """Return daily earthquake counts and magnitude/depth summaries for stored observations."""

    _validate_date_range(observed_from, observed_to)
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        rows = await repository.earthquake_daily_timeline(
            observed_from=observed_from, observed_to=observed_to, source_id=source_id
        )
    else:
        grouped: dict[str, list[dict]] = {}
        for item in _memory_earthquake_rows(observed_from=observed_from, observed_to=observed_to):
            if source_id and item.get("source_id") != source_id:
                continue
            day = _parse_observed_at(item["observed_at"]).date().isoformat()
            grouped.setdefault(day, []).append(item)
        rows = []
        for day, events in sorted(grouped.items()):
            magnitudes, depths = [], []
            for event in events:
                value = event.get("value") if isinstance(event.get("value"), dict) else {}
                try:
                    magnitudes.append(float(value["magnitude"]))
                except (KeyError, TypeError, ValueError):
                    pass
                try:
                    depths.append(float(value["depth_km"]))
                except (KeyError, TypeError, ValueError):
                    pass
            rows.append({
                "date": day,
                "event_count": len(events),
                "max_magnitude": max(magnitudes) if magnitudes else None,
                "avg_depth_km": sum(depths) / len(depths) if depths else None,
            })
    return {
        "data": rows,
        "count": len(rows),
        "request_id": request.state.request_id,
        "notice": "Günlük seri yalnızca ANKA'da saklanan deprem gözlemlerini kapsar; kaynak arşivinin eksiksizliğini göstermez.",
    }


@app.get("/sources/status")
async def source_observability_status(request: Request):
    """Report ANKA-stored coverage; does not probe upstream providers."""
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        stored = await repository.source_observability()
    else:
        with _lock:
            rows = [dict(x) for x in _observations]
            manifests = [dict(x) for x in _source_granules.values()]
        stored = {}
        for source_id in ("afad-earthquake", "nasa-modis-mod35-l2"):
            selected = [x for x in rows if x.get("source_id") == source_id]
            selected_manifests = [x for x in manifests if x.get("source_id") == source_id]
            observed = [_parse_observed_at(x["observed_at"]) for x in selected]
            ingested = [_parse_observed_at(x["ingested_at"]) for x in selected if x.get("ingested_at")]
            manifest_times = [_parse_observed_at(x["ingested_at"]) for x in selected_manifests if x.get("ingested_at")]
            stored[source_id] = {"record_count": len(selected), "newest_observed_at": max(observed) if observed else None,
                "last_ingested_at": max(ingested) if ingested else None, "granule_count": len(selected_manifests),
                "manifest_last_ingested_at": max(manifest_times) if manifest_times else None}
    data = []
    for source_id, label in (("afad-earthquake", "AFAD Deprem"), ("nasa-modis-mod35-l2", "NASA MODIS")):
        item = dict(stored.get(source_id) or {})
        for key in ("newest_observed_at", "last_ingested_at", "manifest_last_ingested_at"):
            value = item.get(key)
            if isinstance(value, datetime):
                item[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        count = int(item.get("record_count") or 0)
        granule_count = int(item.get("granule_count") or 0) if source_id == "nasa-modis-mod35-l2" else None
        data.append({"source_id": source_id, "label": label, "stored_record_count": count,
            "newest_observed_at": item.get("newest_observed_at"), "last_ingested_at": item.get("last_ingested_at"),
            "granule_manifest_count": granule_count, "manifest_last_ingested_at": item.get("manifest_last_ingested_at"),
            "status": "has_stored_data" if count or (granule_count or 0) else "no_stored_data"})
    return {"data": data, "status_scope": "local_storage_only",
        "notice": "Bu uç nokta ANKA'da saklanan kayıtları gösterir; AFAD veya NASA servislerine anlık bağlantı testi yapmaz.",
        "request_id": request.state.request_id}


@app.get("/sources/afad/earthquakes/coverage")
async def afad_earthquake_archive_coverage(request: Request):
    """Describe stored AFAD archive coverage; this is not a completeness guarantee."""
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        coverage = await repository.earthquake_archive_coverage()
    else:
        rows = [
            item for item in _memory_earthquake_rows()
            if item.get("source_id") == AFAD_SOURCE["source_id"]
        ]
        times = [_parse_observed_at(item["observed_at"]) for item in rows]
        provinces = {
            str((item.get("value") or {}).get("province", "")).strip()
            for item in rows
            if isinstance(item.get("value"), dict)
            and str((item.get("value") or {}).get("province", "")).strip()
        }
        coverage = {
            "record_count": len(rows),
            "oldest_observed_at": min(times) if times else None,
            "newest_observed_at": max(times) if times else None,
            "province_count": len(provinces),
        }
    for key in ("oldest_observed_at", "newest_observed_at"):
        value = coverage.get(key)
        if isinstance(value, datetime):
            coverage[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "data": coverage,
        "source": AFAD_SOURCE["source_id"],
        "coverage_status": "stored_records_only",
        "notice": "Bu aralık ANKA'da saklanan kayıtları gösterir; AFAD tarihsel servis kapsamını veya arşivin eksiksizliğini garanti etmez.",
        "request_id": request.state.request_id,
    }


@app.get("/sources/ingestion-runs")
async def list_source_ingestion_runs(
    request: Request,
    source_id: str | None = Query(default=None, min_length=1, max_length=128),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=1000000),
):
    """List durable source ingestion attempts; this is execution history, not live connectivity."""
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        page = await repository.list_ingestion_runs(
            source_id=source_id, limit=limit, offset=offset
        )
        rows, total = page["data"], page["total"]
    else:
        with _lock:
            matching = [
                dict(item) for item in _ingestion_runs
                if source_id is None or item["source_id"] == source_id
            ]
            matching.sort(
                key=lambda item: (item["started_at"], item["run_id"]), reverse=True
            )
            total = len(matching)
            rows = matching[offset:offset + limit]
    for row in rows:
        for key in ("started_at", "completed_at"):
            value = row.get(key)
            if isinstance(value, datetime):
                row[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    next_offset = offset + len(rows) if offset + len(rows) < total else None
    return {
        "data": rows,
        "count": len(rows),
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": next_offset is not None,
        "next_offset": next_offset,
        "history_scope": "recorded_ingestion_attempts",
        "notice": "Bu kayıtlar ANKA üzerinden başlatılmış veri alım denemelerini gösterir; kaynakların anlık erişilebilirliğini ölçmez.",
        "request_id": request.state.request_id,
    }


@app.post("/sources/afad/earthquakes/sync")
async def sync_afad_earthquakes(
    request: Request,
    ingestion_token: str | None = Header(default=None, alias="X-ANKA-Ingestion-Token"),
    limit: int = Query(default=100, ge=1, le=1000),
    min_magnitude: float | None = Query(default=None, ge=0, le=10),
):
    """Fetch latest AFAD events using a configured ingestion token."""
    expected_token = os.getenv("ANKA_INGESTION_TOKEN")
    if not expected_token:
        raise HTTPException(status_code=503, detail="AFAD ingestion token is not configured")
    if not ingestion_token or not hmac.compare_digest(ingestion_token, expected_token):
        raise HTTPException(status_code=401, detail="Invalid ingestion credentials")
    run_id = str(uuid4())
    started_at = datetime.now(timezone.utc)
    started_clock = time.perf_counter()
    run = {
        "run_id": run_id,
        "source_id": AFAD_SOURCE["source_id"],
        "operation": "latest_earthquakes_sync",
        "status": "running",
        "started_at": started_at,
        "completed_at": None,
        "records_fetched": 0,
        "records_inserted": 0,
        "error_code": None,
        "error_message": None,
        "duration_ms": None,
        "request_id": request.state.request_id,
        "parameters": {"limit": limit, "min_magnitude": min_magnitude},
    }
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        await repository.register_source(AFAD_SOURCE)
        await repository.create_ingestion_run(run)
    else:
        with _lock:
            _ingestion_runs.insert(0, run.copy())

    async def finish(status: str, *, fetched: int = 0, inserted: int = 0,
                     error_code: str | None = None, error_message: str | None = None):
        completed_at = datetime.now(timezone.utc)
        result = {
            "status": status,
            "completed_at": completed_at,
            "records_fetched": fetched,
            "records_inserted": inserted,
            "error_code": error_code,
            "error_message": error_message,
            "duration_ms": max(0, int((time.perf_counter() - started_clock) * 1000)),
        }
        if repository is not None:
            await repository.finish_ingestion_run(run_id, result)
        else:
            with _lock:
                for item in _ingestion_runs:
                    if item["run_id"] == run_id:
                        item.update(result)
                        break

    try:
        client = AfadEarthquakeClient()
        records = await client.fetch_latest(limit=limit, min_magnitude=min_magnitude)
    except (AfadSourceError, ValueError):
        await finish(
            "failed", error_code="source_fetch_failed",
            error_message="AFAD kaynağından veri alınamadı; ayrıntılar güvenlik için kaydedilmedi.",
        )
        raise HTTPException(status_code=502, detail="AFAD kaynağından veri alınamadı") from None

    ingested: list[dict] = []
    skipped = 0
    try:
        if repository is not None:
            await repository.register_source(AFAD_SOURCE)
        source = SourceMetadata(**AFAD_SOURCE)
        for record in records:
            try:
                observation = normalize_observation(
                    record, source, ingested_at=datetime.now(timezone.utc)
                )
            except (DataValidationError, ValueError):
                skipped += 1
                continue
            normalized = observation.to_dict()
            if repository is not None:
                stored = await repository.insert_observation(normalized)
                normalized = _serialize_observation(stored)
            else:
                _store_memory_observation(normalized)
            ingested.append(_serialize_observation(normalized))
    except Exception:
        # Keep provider/database details out of the public response and audit row,
        # but retain the traceback in Render logs for actionable diagnosis.
        logger.exception(
            "AFAD ingestion persistence failed request_id=%s ingestion_run_id=%s "
            "records_fetched=%d records_inserted=%d",
            request.state.request_id, run_id, len(records), len(ingested),
        )
        await finish(
            "failed", fetched=len(records), inserted=len(ingested),
            error_code="persistence_failed",
            error_message="Kayıtların ANKA veri tabanına yazılması tamamlanamadı.",
        )
        raise HTTPException(status_code=500, detail="AFAD kayıtları ANKA'ya yazılamadı") from None

    status = "partial" if skipped else "succeeded"
    await finish(status, fetched=len(records), inserted=len(ingested))
    # Keep scheduled-ingestion responses compact; full records remain available
    # through the observations API and execution details through ingestion-runs.
    return {
        "data": None,
        "count": len(ingested),
        "source": AFAD_SOURCE["source_id"],
        "ingestion_run_id": run_id,
        "records_fetched": len(records),
        "records_inserted": len(ingested),
        "records_skipped": skipped,
        "status": status,
        "request_id": request.state.request_id,
    }


def _stored_observation_to_canonical(item: dict) -> Observation:
    """Rebuild the canonical data-engine model from an API/repository row."""
    value = item.get("value")
    if isinstance(value, str):
        value = json.loads(value)
    geometry = item.get("geometry")
    if geometry is None and item.get("longitude") is not None:
        geometry = {"type": "Point", "coordinates": [item["longitude"], item["latitude"]]}
    coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
    longitude, latitude = (coordinates[0], coordinates[1]) if coordinates else (None, None)
    return Observation(
        source_id=item["source_id"],
        source_record_id=item.get("source_record_id"),
        observed_at=_parse_observed_at(item["observed_at"]),
        ingested_at=_parse_observed_at(item["ingested_at"]),
        measurement_type=item["measurement_type"],
        value=value,
        unit=item.get("unit"),
        longitude=longitude,
        latitude=latitude,
        quality=DataQuality(item.get("quality", "unverified")),
        license_ref=item["license_ref"],
    )


@app.get("/observations/quality")
async def observation_quality(
    request: Request,
    source_id: str | None = None,
    measurement_type: str | None = None,
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    max_age_seconds: float = Query(default=86400.0, ge=0, le=31536000),
    future_tolerance_seconds: float = Query(default=300.0, ge=0, le=86400),
    limit: int = Query(default=500, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=1000000),
):
    """Assess one page of stored observations; not scientific validation."""
    _validate_date_range(observed_from, observed_to)
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        rows = await repository.list_observations(
            source_id=source_id,
            measurement_type=measurement_type,
            observed_from=observed_from,
            observed_to=observed_to,
            limit=limit + 1,
            offset=offset,
        )
    else:
        with _lock:
            rows = [dict(item) for item in _observations]
        rows = [
            item for item in rows
            if (source_id is None or item.get("source_id") == source_id)
            and (measurement_type is None or item.get("measurement_type") == measurement_type)
            and (observed_from is None or _parse_observed_at(item["observed_at"]) >= observed_from)
            and (observed_to is None or _parse_observed_at(item["observed_at"]) <= observed_to)
        ]
        rows.sort(
            key=lambda item: (
                _parse_observed_at(item["observed_at"]),
                str(item.get("source_id") or ""),
                str(item.get("source_record_id") or ""),
            ),
            reverse=True,
        )
        rows = rows[offset:offset + limit + 1]

    has_more = len(rows) > limit
    rows = rows[:limit]

    try:
        canonical = [_stored_observation_to_canonical(item) for item in rows]
        result = assess_observations_quality(
            canonical,
            as_of=datetime.now(timezone.utc),
            max_age_seconds=max_age_seconds,
            future_tolerance_seconds=future_tolerance_seconds,
        )
    except (ValueError, TypeError, KeyError) as error:
        raise HTTPException(status_code=422, detail=f"stored observations cannot be quality-assessed: {error}") from error

    for report, observation in zip(result["reports"], canonical, strict=True):
        report["observation"] = {
            "source_record_id": observation.source_record_id,
            "source_id": observation.source_id,
            "measurement_type": observation.measurement_type,
            "observed_at": observation.observed_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "longitude": observation.longitude,
            "latitude": observation.latitude,
        }

    result["filters"] = {
        "source_id": source_id,
        "measurement_type": measurement_type,
        "observed_from": observed_from.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if observed_from else None,
        "observed_to": observed_to.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if observed_to else None,
        "max_age_seconds": max_age_seconds,
        "future_tolerance_seconds": future_tolerance_seconds,
        "limit": limit,
        "offset": offset,
    }
    result["pagination"] = {
        "offset": offset,
        "limit": limit,
        "returned": len(rows),
        "has_more": has_more,
        "next_offset": offset + len(rows) if has_more else None,
    }
    result["request_id"] = request.state.request_id
    result["notice"] = (
        "Bu değerlendirme kayıt bütünlüğü, koordinat ve zaman tutarlılığı kontrolleridir; "
        "bağımsız bilimsel doğrulama, olay etkisi veya risk tahmini değildir. "
        "Yalnızca ANKA'da saklanan ve bu sayfada döndürülen kayıtları kapsar."
    )
    return result


@app.get("/observations/fusion")
async def fused_observations(
    request: Request,
    observed_from: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    observed_to: datetime | None = Query(default=None, description="Inclusive ISO-8601 timestamp with timezone"),
    max_distance_km: float = Query(default=25.0, gt=0, le=20000),
    max_time_delta_seconds: float = Query(default=3600.0, gt=0, le=31536000),
    limit: int = Query(default=500, ge=1, le=500),
):
    """Correlate stored cross-source observations without merging raw measurements."""
    _validate_date_range(observed_from, observed_to)
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        rows = await repository.list_observations(
            observed_from=observed_from,
            observed_to=observed_to,
            limit=limit,
        )
    else:
        with _lock:
            rows = [dict(item) for item in _observations]
        rows = [
            item for item in rows
            if (observed_from is None or _parse_observed_at(item["observed_at"]) >= observed_from)
            and (observed_to is None or _parse_observed_at(item["observed_at"]) <= observed_to)
        ]
        rows.sort(key=lambda item: _parse_observed_at(item["observed_at"]), reverse=True)
        rows = rows[:limit]

    try:
        canonical = [_stored_observation_to_canonical(item) for item in rows]
        result = correlate_observations(
            canonical,
            max_distance_km=max_distance_km,
            max_time_delta_seconds=max_time_delta_seconds,
        )
    except (FusionError, DataValidationError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=422, detail=f"stored observations cannot be fused: {error}") from error

    payload = result.to_dict()
    payload["filters"] = {
        "observed_from": observed_from.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if observed_from else None,
        "observed_to": observed_to.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if observed_to else None,
        "max_distance_km": max_distance_km,
        "max_time_delta_seconds": max_time_delta_seconds,
        "limit": limit,
    }
    payload["count"] = len(result.observations)
    payload["link_count"] = len(result.links)
    payload["request_id"] = request.state.request_id
    payload["notice"] = (
        "Bağlantılar yalnızca farklı kaynaklı gözlemler arasındaki zaman-konum yakınlığını gösterir; "
        "nedensellik, doğrulanmış etki veya risk tahmini değildir. Sonuçlar yalnızca ANKA'da saklanan "
        "ve sorgu limitine giren kayıtları kapsar."
    )
    return payload

@app.get("/sources/cisa/known-exploited-vulnerabilities")
async def cisa_known_exploited_vulnerabilities(
    request: Request,
    q: str | None = Query(default=None, min_length=1, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
):
    """Return cached public CISA KEV entries for defensive awareness."""
    try:
        catalog = await get_kev_catalog()
    except CisaKevSourceError:
        raise HTTPException(
            status_code=502,
            detail="CISA güvenlik kataloğuna şu anda erişilemiyor.",
        ) from None

    entries = catalog["vulnerabilities"]
    if q:
        needle = q.casefold()
        searchable_fields = (
            "cveID", "vendorProject", "product", "vulnerabilityName", "shortDescription"
        )
        entries = [
            item for item in entries
            if any(needle in str(item.get(field, "")).casefold() for field in searchable_fields)
        ]

    return {
        "data": entries[:limit],
        "count": min(len(entries), limit),
        "total": len(entries),
        "limit": limit,
        "query": q,
        "source": {
            "id": "cisa-kev",
            "name": "CISA Known Exploited Vulnerabilities",
            "url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
            "feed_url": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
            "catalog_version": catalog.get("catalogVersion"),
            "date_released": catalog.get("dateReleased"),
            "catalog_count": catalog.get("count"),
            "fetched_at": catalog.get("fetched_at"),
        },
        "notice": (
            "Bu katalog, kamuya açık ve bilinen istismar edilen zafiyetleri listeler; "
            "tek başına ANKA kullanıcısının sistemlerinde zafiyet bulunduğunu göstermez."
        ),
        "request_id": request.state.request_id,
    }
