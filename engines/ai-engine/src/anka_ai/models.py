"""Typed, source-aware AI finding models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class FindingStatus(str, Enum):
    SUPPORTED = "supported"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    CONFLICTING_EVIDENCE = "conflicting_evidence"


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    source_id: str
    summary: str
    observed_at: datetime
    quality: str = "unverified"

    def __post_init__(self) -> None:
        for field in ("evidence_id", "source_id", "summary"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        object.__setattr__(self, "observed_at", self.observed_at.astimezone(timezone.utc))
        if self.quality not in {"verified", "partial", "unverified", "stale"}:
            raise ValueError("unsupported evidence quality")


@dataclass(frozen=True, slots=True)
class Finding:
    statement: str
    status: FindingStatus
    evidence_ids: tuple[str, ...]
    confidence: float | None
    limitations: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.statement, str) or not self.statement.strip():
            raise ValueError("statement must be a non-empty string")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if self.status == FindingStatus.SUPPORTED and not self.evidence_ids:
            raise ValueError("supported findings require evidence")
