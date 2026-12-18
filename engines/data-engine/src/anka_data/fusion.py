"""Conservative cross-source observation correlation for ANKA.

Fusion links nearby observations without collapsing unlike measurements into
a synthetic value. Original source identity and payloads remain intact.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from typing import Iterable

from .models import Observation


class FusionError(ValueError):
    """Raised when fusion thresholds or input records are invalid."""


@dataclass(frozen=True, slots=True)
class FusionLink:
    left_index: int
    right_index: int
    distance_km: float
    time_delta_seconds: float


@dataclass(frozen=True, slots=True)
class FusionResult:
    observations: tuple[Observation, ...]
    links: tuple[FusionLink, ...]
    duplicate_count: int

    def to_dict(self) -> dict:
        return {
            "observations": [item.to_dict() for item in self.observations],
            "links": [
                {
                    "left_index": link.left_index,
                    "right_index": link.right_index,
                    "distance_km": round(link.distance_km, 6),
                    "time_delta_seconds": round(link.time_delta_seconds, 3),
                }
                for link in self.links
            ],
            "duplicate_count": self.duplicate_count,
            "fusion_semantics": "cross-source-correlation; original observations preserved",
        }


def _distance_km(left: Observation, right: Observation) -> float:
    lat1, lat2 = radians(left.latitude), radians(right.latitude)
    dlat = lat2 - lat1
    dlon = radians(right.longitude - left.longitude)
    value = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 6371.0088 * 2 * asin(sqrt(min(1.0, value)))


def correlate_observations(
    observations: Iterable[Observation],
    *,
    max_distance_km: float = 25.0,
    max_time_delta_seconds: float = 3600.0,
) -> FusionResult:
    """Deduplicate provider records and link cross-source observations.

    A link is emitted only when both records have coordinates, originate from
    different sources, and satisfy both distance and time thresholds. Records
    without location remain in the result but are not spatially correlated.
    """
    if not isinstance(max_distance_km, (int, float)) or not 0 < max_distance_km <= 20000:
        raise FusionError("max_distance_km must be greater than 0 and at most 20000")
    if not isinstance(max_time_delta_seconds, (int, float)) or not 0 < max_time_delta_seconds <= 31536000:
        raise FusionError("max_time_delta_seconds must be greater than 0 and at most one year")

    unique: list[Observation] = []
    seen: dict[tuple[str, str], Observation] = {}
    duplicate_count = 0
    for item in observations:
        if not isinstance(item, Observation):
            raise FusionError("all inputs must be canonical Observation instances")
        if item.source_record_id is None:
            unique.append(item)
            continue
        key = (item.source_id, item.source_record_id)
        previous = seen.get(key)
        if previous is None:
            seen[key] = item
            unique.append(item)
        elif previous.to_dict() == item.to_dict():
            duplicate_count += 1
        else:
            raise FusionError(
                f"conflicting duplicate for source_id={item.source_id!r}, "
                f"source_record_id={item.source_record_id!r}"
            )

    links: list[FusionLink] = []
    for left_index, left in enumerate(unique):
        if left.longitude is None or left.latitude is None:
            continue
        for right_index in range(left_index + 1, len(unique)):
            right = unique[right_index]
            if right.source_id == left.source_id:
                continue
            if right.longitude is None or right.latitude is None:
                continue
            time_delta = abs((right.observed_at - left.observed_at).total_seconds())
            if time_delta > max_time_delta_seconds:
                continue
            distance = _distance_km(left, right)
            if distance <= max_distance_km:
                links.append(FusionLink(left_index, right_index, distance, time_delta))

    return FusionResult(tuple(unique), tuple(links), duplicate_count)
