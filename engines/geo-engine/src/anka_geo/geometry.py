"""Validated WGS84 coordinate and bounding-box primitives."""

from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, isfinite, radians, sin, sqrt

EARTH_MEAN_RADIUS_M = 6_371_008.8


@dataclass(frozen=True, slots=True)
class Coordinate:
    """A longitude/latitude pair in WGS84 decimal degrees."""

    longitude: float
    latitude: float

    def __post_init__(self) -> None:
        if not isfinite(self.longitude) or not -180 <= self.longitude <= 180:
            raise ValueError("longitude must be finite and between -180 and 180")
        if not isfinite(self.latitude) or not -90 <= self.latitude <= 90:
            raise ValueError("latitude must be finite and between -90 and 90")

    def as_geojson(self) -> list[float]:
        """Return GeoJSON coordinate order: longitude, latitude."""
        return [self.longitude, self.latitude]


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """A WGS84 bbox; west > east represents an antimeridian-crossing box."""

    west: float
    south: float
    east: float
    north: float

    def __post_init__(self) -> None:
        values = (self.west, self.south, self.east, self.north)
        if not all(isfinite(value) for value in values):
            raise ValueError("bounding-box values must be finite")
        if not -180 <= self.west <= 180 or not -180 <= self.east <= 180:
            raise ValueError("bbox longitudes must be between -180 and 180")
        if not -90 <= self.south <= 90 or not -90 <= self.north <= 90:
            raise ValueError("bbox latitudes must be between -90 and 90")
        if self.south > self.north:
            raise ValueError("bbox south must not exceed north")

    def contains(self, point: Coordinate) -> bool:
        """Return whether a point lies inside this bbox, edges included."""
        in_longitude = (
            self.west <= point.longitude <= self.east
            if self.west <= self.east
            else point.longitude >= self.west or point.longitude <= self.east
        )
        return in_longitude and self.south <= point.latitude <= self.north

    def as_geojson_bbox(self) -> list[float]:
        return [self.west, self.south, self.east, self.north]


def haversine_distance_m(
    first: Coordinate,
    second: Coordinate,
) -> float:
    """Calculate great-circle distance between two WGS84 coordinates in metres."""
    lat1, lat2 = radians(first.latitude), radians(second.latitude)
    delta_lat = lat2 - lat1
    delta_lon = radians(second.longitude - first.longitude)
    haversine = (
        sin(delta_lat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    )
    central_angle = 2 * asin(sqrt(min(1.0, haversine)))
    return EARTH_MEAN_RADIUS_M * central_angle
