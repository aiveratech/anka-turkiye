"""Small, strict GeoJSON geometry validator (RFC 7946 coordinate order)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Any

from .geometry import Coordinate


class GeoJSONValidationError(ValueError):
    """Raised when a GeoJSON geometry is malformed or unsupported."""


def _coordinate(value: Any) -> Coordinate:
    if (
        not isinstance(value, Sequence)
        or isinstance(value, (str, bytes))
        or len(value) < 2
    ):
        raise GeoJSONValidationError("a position must contain longitude and latitude")
    try:
        longitude, latitude = float(value[0]), float(value[1])
        if not isfinite(longitude) or not isfinite(latitude):
            raise ValueError
        return Coordinate(longitude, latitude)
    except (TypeError, ValueError) as error:
        raise GeoJSONValidationError("position contains invalid WGS84 coordinates") from error


def _positions(value: Any, minimum: int = 1) -> list[Coordinate]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise GeoJSONValidationError("coordinates must be an array")
    points = [_coordinate(item) for item in value]
    if len(points) < minimum:
        raise GeoJSONValidationError(f"at least {minimum} positions are required")
    return points


def validate_geometry(geometry: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and return a JSON-compatible GeoJSON geometry.

    Supported types: Point, MultiPoint, LineString, MultiLineString,
    Polygon and MultiPolygon. GeometryCollection is intentionally excluded
    until nested-geometry policy is implemented.
    """
    if not isinstance(geometry, Mapping):
        raise GeoJSONValidationError("geometry must be an object")

    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")

    if kind == "Point":
        _coordinate(coordinates)
    elif kind == "MultiPoint":
        _positions(coordinates)
    elif kind == "LineString":
        _positions(coordinates, minimum=2)
    elif kind == "MultiLineString":
        if not isinstance(coordinates, Sequence) or isinstance(coordinates, (str, bytes)):
            raise GeoJSONValidationError("MultiLineString coordinates must be an array")
        if not coordinates:
            raise GeoJSONValidationError("MultiLineString must not be empty")
        for line in coordinates:
            _positions(line, minimum=2)
    elif kind == "Polygon":
        _validate_polygon(coordinates)
    elif kind == "MultiPolygon":
        if not isinstance(coordinates, Sequence) or isinstance(coordinates, (str, bytes)):
            raise GeoJSONValidationError("MultiPolygon coordinates must be an array")
        if not coordinates:
            raise GeoJSONValidationError("MultiPolygon must not be empty")
        for polygon in coordinates:
            _validate_polygon(polygon)
    else:
        raise GeoJSONValidationError(f"unsupported geometry type: {kind!r}")

    return {"type": kind, "coordinates": coordinates}


def _validate_polygon(coordinates: Any) -> None:
    if not isinstance(coordinates, Sequence) or isinstance(coordinates, (str, bytes)):
        raise GeoJSONValidationError("Polygon coordinates must be an array of rings")
    if not coordinates:
        raise GeoJSONValidationError("Polygon must contain an exterior ring")
    for ring in coordinates:
        points = _positions(ring, minimum=4)
        if points[0] != points[-1]:
            raise GeoJSONValidationError("polygon linear rings must be closed")
