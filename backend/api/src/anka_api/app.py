"""FastAPI application exposing ANKA observation APIs."""

from __future__ import annotations

import json
import math
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

import asyncpg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from anka_data.models import SourceMetadata
from anka_data.normalize import DataValidationError, normalize_observation
from anka_api.database import ObservationRepository
from afad_source import AFAD_SOURCE, AfadEarthquakeClient, AfadSourceError


_observations: list[dict] = []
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
            # Keep the API process available, but do not report it as fully healthy.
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
    """Liveness endpoint: reports process health separately from database readiness."""
    repository = getattr(request.app.state, "repository", None)
    configured_status = getattr(request.app.state, "database_status", "not_configured")
    database_status = configured_status
    if repository is not None:
        try:
            async with request.app.state.pool.acquire() as connection:
                await connection.fetchval("SELECT 1")
            database_status = "connected"
        except Exception:
            database_status = "unavailable"
    return {
        "status": "healthy" if database_status == "connected" else "degraded",
        "service": "anka-backend-api",
        "version": app.version,
        "database": database_status,
        "database_configured": database_status != "not_configured",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


@app.get("/ready")
async def readiness(request: Request):
    """Readiness endpoint: returns 503 unless the configured PostGIS database is reachable."""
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
