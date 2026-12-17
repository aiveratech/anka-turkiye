"""Stable, framework-neutral API response contracts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar


T = TypeVar("T")


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class ApiError:
    code: str
    message: str
    request_id: str

    def __post_init__(self) -> None:
        for field in ("code", "message", "request_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")


@dataclass(frozen=True, slots=True)
class ApiResponse(Generic[T]):
    data: T | None
    request_id: str
    error: ApiError | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, str) or not self.request_id.strip():
            raise ValueError("request_id must be a non-empty string")
        if self.error is not None and self.data is not None:
            raise ValueError("error responses must not include data")
