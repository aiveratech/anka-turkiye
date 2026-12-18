"""Transparent, non-destructive quality assessment for canonical observations.

The assessment reports completeness and time-window issues separately from
provider-supplied quality. It never upgrades an observation to "verified".
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from typing import Iterable

from .models import DataQuality, Observation


@dataclass(frozen=True, slots=True)
class QualityFinding:
    code: str
    severity: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


@dataclass(frozen=True, slots=True)
class ObservationQualityReport:
    assessment: str
    source_quality: str
    observed_age_seconds: float
    findings: tuple[QualityFinding, ...]

    def to_dict(self) -> dict:
        return {
            "assessment": self.assessment,
            "source_quality": self.source_quality,
            "observed_age_seconds": round(self.observed_age_seconds, 3),
            "findings": [finding.to_dict() for finding in self.findings],
            "verification_semantics": (
                "assessment checks completeness and time consistency only; "
                "it is not independent scientific validation"
            ),
        }


def assess_observation_quality(
    observation: Observation,
    *,
    as_of: datetime,
    max_age_seconds: float = 86400.0,
    future_tolerance_seconds: float = 300.0,
) -> ObservationQualityReport:
    """Assess one observation without changing its source quality or value."""
    if not isinstance(observation, Observation):
        raise TypeError("observation must be a canonical Observation")
    if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be a timezone-aware datetime")
    for name, value in (
        ("max_age_seconds", max_age_seconds),
        ("future_tolerance_seconds", future_tolerance_seconds),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite non-negative number")

    now = as_of.astimezone(timezone.utc)
    observed = observation.observed_at.astimezone(timezone.utc)
    age = (now - observed).total_seconds()
    findings: list[QualityFinding] = []

    if age < -future_tolerance_seconds:
        findings.append(QualityFinding(
            "future_observation", "error",
            "Observation timestamp is later than the assessment time beyond the allowed tolerance.",
        ))
    elif age > max_age_seconds:
        findings.append(QualityFinding(
            "stale_observation", "warning",
            "Observation is older than the configured freshness window.",
        ))

    if observation.source_record_id is None:
        findings.append(QualityFinding(
            "missing_source_record_id", "warning",
            "Source record identifier is absent; source-level traceability is reduced.",
        ))
    if observation.longitude is None or observation.latitude is None:
        findings.append(QualityFinding(
            "missing_coordinates", "warning",
            "Coordinates are absent; this observation cannot be placed on the map.",
        ))
    if observation.quality != DataQuality.VERIFIED:
        findings.append(QualityFinding(
            "source_quality_not_verified", "info",
            f"Provider quality state is '{observation.quality.value}'; ANKA does not independently validate it.",
        ))

    if any(item.severity == "error" for item in findings):
        assessment = "invalid"
    elif any(item.severity == "warning" for item in findings):
        assessment = "partial"
    else:
        assessment = "complete"

    return ObservationQualityReport(
        assessment=assessment,
        source_quality=observation.quality.value,
        observed_age_seconds=age,
        findings=tuple(findings),
    )


def assess_observations_quality(
    observations: Iterable[Observation],
    *,
    as_of: datetime,
    max_age_seconds: float = 86400.0,
    future_tolerance_seconds: float = 300.0,
) -> dict:
    """Return a stable aggregate summary and per-record quality reports."""
    items = list(observations)
    reports = [
        assess_observation_quality(
            item,
            as_of=as_of,
            max_age_seconds=max_age_seconds,
            future_tolerance_seconds=future_tolerance_seconds,
        )
        for item in items
    ]
    counts = {name: 0 for name in ("complete", "partial", "invalid")}
    for report in reports:
        counts[report.assessment] += 1
    return {
        "total": len(items),
        "assessment_counts": counts,
        "reports": [report.to_dict() for report in reports],
        "verification_semantics": (
            "quality assessment is a completeness and freshness check, "
            "not independent scientific validation"
        ),
    }
