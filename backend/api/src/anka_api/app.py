"""FastAPI application exposing the first ANKA service endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from anka_data.models import SourceMetadata
from anka_data.normalize import DataValidationError, normalize_observation

app = FastAPI(
    title="ANKA Türkiye API",
    version="0.2.0",
    description="Source-aware geospatial observation API prototype.",
)

_observations: list[dict] = []
_lock = RLock()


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
def health():
    return {
        "status": "healthy",
        "service": "anka-backend-api",
        "version": app.version,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


@app.post("/observations", status_code=201)
def create_observation(payload: ObservationInput, request: Request):
    source = SourceMetadata(**payload.source.model_dump())
    normalized_payload = payload.model_dump(exclude={"source"})
    normalized_payload["record_id"] = normalized_payload.pop("record_id")
    try:
        observation = normalize_observation(
            normalized_payload,
            source,
            ingested_at=datetime.now(timezone.utc),
        )
    except (DataValidationError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    result = observation.to_dict()
    with _lock:
        _observations.append(result)
    return {
        "data": result,
        "request_id": request.state.request_id,
    }


@app.get("/observations")
def list_observations(
    request: Request,
    source_id: str | None = None,
    measurement_type: str | None = None,
    limit: int = 100,
):
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    with _lock:
        items = list(_observations)
    if source_id:
        items = [item for item in items if item["source_id"] == source_id]
    if measurement_type:
        items = [item for item in items if item["measurement_type"] == measurement_type]
    return {
        "data": items[-limit:],
        "count": min(len(items), limit),
        "request_id": request.state.request_id,
    }
