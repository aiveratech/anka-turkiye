"""FastAPI application exposing ANKA observation APIs."""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

import asyncpg
from fastapi import FastAPI, HTTPException, Request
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


@asynccontextmanager
async def lifespan(application: FastAPI):
    database_url = os.getenv("DATABASE_URL")
    application.state.repository = None
    if database_url:
        pool = await asyncpg.create_pool(database_url, min_size=1, max_size=10)
        application.state.pool = pool
        application.state.repository = ObservationRepository(pool)
    try:
        yield
    finally:
        pool = getattr(application.state, "pool", None)
        if pool is not None:
            await pool.close()


app = FastAPI(
    title="ANKA Türkiye API",
    version="0.3.0",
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
    value: float | int | str | bool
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
    database_status = "not_configured"
    if repository is not None:
        try:
            async with request.app.state.pool.acquire() as connection:
                await connection.fetchval("SELECT 1")
            database_status = "connected"
        except Exception:
            database_status = "unavailable"
    status = "healthy" if database_status in {"connected", "not_configured"} else "degraded"
    return {
        "status": status,
        "service": "anka-backend-api",
        "version": app.version,
        "database": database_status,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


@app.post("/observations", status_code=201)
async def create_observation(payload: ObservationInput, request: Request):
    source = SourceMetadata(**payload.source.model_dump())
    normalized_payload = payload.model_dump(exclude={"source"})
    try:
        observation = normalize_observation(
            normalized_payload,
            source,
            ingested_at=datetime.now(timezone.utc),
        )
    except (DataValidationError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    result = observation.to_dict()
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        await repository.register_source(payload.source.model_dump())
        result = await repository.insert_observation(result)
        if isinstance(result.get("value"), str):
            result["value"] = json.loads(result["value"])
        if result.get("longitude") is not None:
            result["geometry"] = {
                "type": "Point",
                "coordinates": [result.pop("longitude"), result.pop("latitude")],
            }
        else:
            result["geometry"] = None
        for key in ("observed_at", "ingested_at"):
            value = result.get(key)
            if isinstance(value, datetime):
                result[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    else:
        _store_memory_observation(result)

    return {"data": result, "request_id": request.state.request_id}


@app.get("/observations")
async def list_observations(
    request: Request,
    source_id: str | None = None,
    measurement_type: str | None = None,
    limit: int = 100,
):
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    repository = getattr(request.app.state, "repository", None)
    if repository is not None:
        items = await repository.list_observations(
            source_id=source_id, measurement_type=measurement_type, limit=limit
        )
        for item in items:
            if isinstance(item.get("value"), str):
                item["value"] = json.loads(item["value"])
            if item.get("longitude") is not None:
                item["geometry"] = {
                    "type": "Point",
                    "coordinates": [item.pop("longitude"), item.pop("latitude")],
                }
            else:
                item["geometry"] = None
            for key in ("observed_at", "ingested_at"):
                value = item.get(key)
                if isinstance(value, datetime):
                    item[key] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    else:
        with _lock:
            items = list(_observations)
        if source_id:
            items = [item for item in items if item["source_id"] == source_id]
        if measurement_type:
            items = [item for item in items if item["measurement_type"] == measurement_type]
        items = items[-limit:]
    return {"data": items, "count": len(items), "request_id": request.state.request_id}


@app.post("/sources/afad/earthquakes/sync")
async def sync_afad_earthquakes(
    request: Request,
    limit: int = 100,
    min_magnitude: float | None = None,
):
    """Fetch latest AFAD events and ingest them with source attribution."""
    client = AfadEarthquakeClient()
    try:
        records = await client.fetch_latest(limit=limit, min_magnitude=min_magnitude)
    except (AfadSourceError, ValueError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    source = SourceMetadata(**AFAD_SOURCE)
    repository = getattr(request.app.state, "repository", None)
    ingested: list[dict] = []
    for record in records:
        try:
            observation = normalize_observation(
                record, source, ingested_at=datetime.now(timezone.utc)
            )
        except (DataValidationError, ValueError) as error:
            # Do not silently store malformed upstream records.
            continue
        normalized = observation.to_dict()
        if repository is not None:
            await repository.register_source(AFAD_SOURCE)
            stored = await repository.insert_observation(normalized)
            stored_value = stored.get("value")
            if isinstance(stored_value, str):
                stored_value = json.loads(stored_value)
            normalized = {
                "observation_id": stored.get("observation_id"),
                "source_id": stored["source_id"],
                "source_record_id": stored.get("source_record_id"),
                "observed_at": stored["observed_at"].isoformat() if isinstance(stored["observed_at"], datetime) else stored["observed_at"],
                "ingested_at": stored["ingested_at"].isoformat() if isinstance(stored["ingested_at"], datetime) else stored["ingested_at"],
                "measurement_type": stored["measurement_type"],
                "value": stored_value,
                "unit": stored.get("unit"),
                "geometry": (
                    {"type": "Point", "coordinates": [stored["longitude"], stored["latitude"]]}
                    if stored.get("longitude") is not None else None
                ),
                "quality": stored["quality"],
                "license_ref": stored["license_ref"],
            }
        else:
            _store_memory_observation(normalized)
        ingested.append(normalized)

    return {
        "data": ingested,
        "count": len(ingested),
        "source": AFAD_SOURCE["source_id"],
        "request_id": request.state.request_id,
        "notice": "AFAD is the originating source; observations are marked unverified pending ANKA validation.",
    }
