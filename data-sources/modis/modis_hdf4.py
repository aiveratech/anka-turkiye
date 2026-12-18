"""Minimal MOD35_L2 HDF4 reader; geolocation/reprojection is intentionally separate."""
from __future__ import annotations

from pathlib import Path
import hashlib
from numbers import Integral
from typing import Any
import re
from datetime import datetime, timedelta, timezone


class ModisHdfError(ValueError):
    """Raised when a MOD35_L2 HDF4 file cannot be read safely."""


def decode_cloud_mask_byte0(value: int) -> dict[str, Any]:
    """Decode documented MOD35_L2 first-byte flags without inventing a score."""
    if isinstance(value, bool) or not isinstance(value, Integral) or not 0 <= int(value) <= 255:
        raise ModisHdfError("Cloud_Mask byte 0 must be an integer from 0 to 255")
    raw = int(value)
    determined = bool(raw & 0b00000001)
    confidence_code = (raw >> 1) & 0b11
    confidence_labels = {
        0: "confident_cloudy",
        1: "uncertain",
        2: "probably_clear",
        3: "confident_clear",
    }
    surface_labels = {0: "water", 1: "coastal", 2: "desert", 3: "land"}
    return {
        "status": "determined" if determined else "not_determined",
        "cloudiness_code": confidence_code if determined else None,
        "cloudiness": confidence_labels[confidence_code] if determined else "not_determined",
        "day_night": ("day" if raw & 0b00001000 else "night") if determined else None,
        "sunglint": (not bool(raw & 0b00010000)) if determined else None,
        "snow_ice_background": (not bool(raw & 0b00100000)) if determined else None,
        "surface_type_code": ((raw >> 6) & 0b11) if determined else None,
        "surface_type": surface_labels[(raw >> 6) & 0b11] if determined else None,
        "interpretation_source": "NASA MOD35_L2 Cloud_Mask byte 0 bit definitions",
        "is_independent_validation": False,
    }


def read_cloud_mask_byte0(file_path: str | Path, dataset_name: str = "Cloud_Mask") -> dict[str, Any]:
    """Read byte 0 from the six-byte-per-pixel Cloud_Mask SDS.

    Requires the optional pyhdf package. Returns the native swath grid only;
    it does not claim geographic alignment with a map tile or RGB image.
    """
    path = Path(file_path)
    if not path.is_file():
        raise ModisHdfError("HDF4 file does not exist")
    try:
        from pyhdf.SD import SD, SDC
    except ImportError as exc:
        raise ModisHdfError("HDF4 reading requires the optional 'pyhdf' package") from exc

    handle = None
    try:
        try:
            handle = SD(str(path), SDC.READ)
        except Exception as exc:
            raise ModisHdfError("Unable to open MODIS HDF4 file") from exc
        try:
            dataset = handle.select(dataset_name)
        except Exception as exc:
            raise ModisHdfError(f"Required SDS not found: {dataset_name}") from exc
        info = dataset.info()
        dimensions = info[2] if len(info) > 2 else None
        if not isinstance(dimensions, (tuple, list)) or len(dimensions) != 3:
            raise ModisHdfError("Cloud_Mask SDS must have three dimensions: byte, along-swath, across-swath")
        if dimensions[0] != 6 or dimensions[1] <= 0 or dimensions[2] <= 0:
            raise ModisHdfError("Unexpected Cloud_Mask SDS dimensions")
        values = dataset.get()
        rows, columns = dimensions[1], dimensions[2]
        try:
            actual_shape = (len(values), len(values[0]))
            if any(len(byte_plane) != rows for byte_plane in values):
                raise ValueError("ragged Cloud_Mask byte plane")
            if any(len(row_values) != columns for byte_plane in values for row_values in byte_plane):
                raise ValueError("ragged Cloud_Mask row")
        except (TypeError, IndexError, KeyError, ValueError) as exc:
            raise ModisHdfError("Cloud_Mask data does not match its declared dimensions") from exc
        if actual_shape != (6, rows):
            raise ModisHdfError("Cloud_Mask data does not match its declared dimensions")
        byte0 = []
        for row in range(rows):
            output_row = []
            for column in range(columns):
                raw_value = values[0][row][column]
                if isinstance(raw_value, bool) or not isinstance(raw_value, Integral):
                    raise ModisHdfError("Cloud_Mask values must be integers")
                value = int(raw_value)
                if value < 0 or value > 255:
                    raise ModisHdfError("Cloud_Mask contains a value outside byte range")
                output_row.append(value)
            byte0.append(output_row)
        return {
            "valid": True,
            "dataset": dataset_name,
            "byte_index": 0,
            "rows": rows,
            "columns": columns,
            "byte0": byte0,
            "grid": "native-modis-swath",
            "georeferenced": False,
            "alignment_status": "not-aligned",
            "source_file": path.name,
        }
    finally:
        if handle is not None:
            handle.end()


def read_geolocation_5km(file_path: str | Path) -> dict[str, Any]:
    """Read native 5-km Latitude/Longitude SDS arrays without resampling.

    MOD35_L2 stores geolocation at 5-km resolution while Cloud_Mask is 1-km.
    The returned coordinates therefore describe a separate grid and are not
    expanded or interpolated to the Cloud_Mask grid.
    """
    path = Path(file_path)
    if not path.is_file():
        raise ModisHdfError("HDF4 file does not exist")
    try:
        from pyhdf.SD import SD, SDC
    except ImportError as exc:
        raise ModisHdfError("HDF4 reading requires the optional 'pyhdf' package") from exc

    handle = None
    try:
        try:
            handle = SD(str(path), SDC.READ)
        except Exception as exc:
            raise ModisHdfError("Unable to open MODIS HDF4 file") from exc
        arrays = {}
        for name in ("Latitude", "Longitude"):
            try:
                dataset = handle.select(name)
                info = dataset.info()
                dimensions = info[2] if len(info) > 2 else None
                if not isinstance(dimensions, (tuple, list)) or len(dimensions) != 2:
                    raise ModisHdfError(f"{name} SDS must be a two-dimensional 5-km grid")
                if dimensions[0] <= 0 or dimensions[1] <= 0:
                    raise ModisHdfError(f"{name} SDS dimensions must be positive")
                values = dataset.get()
                rows, columns = dimensions
                try:
                    actual_shape = (len(values), len(values[0]))
                    if any(len(value_row) != columns for value_row in values):
                        raise ValueError("ragged geolocation array")
                except (TypeError, IndexError, KeyError, ValueError) as exc:
                    raise ModisHdfError(f"{name} data does not match its declared dimensions") from exc
                if actual_shape != (rows, columns):
                    raise ModisHdfError(f"{name} data does not match its declared dimensions")
                grid = []
                for row in range(rows):
                    output_row = []
                    for column in range(columns):
                        value = float(values[row][column])
                        limit = 90 if name == "Latitude" else 180
                        if not (-limit <= value <= limit):
                            raise ModisHdfError(f"{name} contains a coordinate outside its valid range")
                        output_row.append(value)
                    grid.append(output_row)
                arrays[name] = grid
                arrays[f"{name}_shape"] = (rows, columns)
            except ModisHdfError:
                raise
            except Exception as exc:
                raise ModisHdfError(f"Unable to read required {name} SDS") from exc

        if arrays["Latitude_shape"] != arrays["Longitude_shape"]:
            raise ModisHdfError("Latitude and Longitude SDS dimensions do not match")
        rows, columns = arrays["Latitude_shape"]
        return {
            "valid": True,
            "latitude": arrays["Latitude"],
            "longitude": arrays["Longitude"],
            "rows": rows,
            "columns": columns,
            "grid": "native-modis-5km-geolocation",
            "resolution_km_at_nadir": 5,
            "aligned_to_cloud_mask": False,
            "alignment_status": "separate-5km-geolocation-grid",
            "source_file": path.name,
        }
    finally:
        if handle is not None:
            handle.end()


def sample_cloud_mask_centers(
    cloud_mask_byte0: list[list[int]], geolocation_rows: int, geolocation_columns: int
) -> dict[str, Any]:
    """Select the 1-km center pixel (3,3; one-based) for each 5-km geolocation.

    MOD35_L2 geolocation is copied from the center 1-km input pixel in each
    5x5 block. The final four across-swath 1-km pixels may be dropped, so
    the Cloud_Mask width may exceed five times the geolocation width by 0..4.
    This samples matching observations; it does not interpolate coordinates
    or reproject the swath.
    """
    if not isinstance(geolocation_rows, int) or isinstance(geolocation_rows, bool):
        raise ModisHdfError("Geolocation dimensions must be integers")
    if not isinstance(geolocation_columns, int) or isinstance(geolocation_columns, bool):
        raise ModisHdfError("Geolocation dimensions must be integers")
    if geolocation_rows <= 0 or geolocation_columns <= 0:
        raise ModisHdfError("Geolocation dimensions must be positive")
    if not isinstance(cloud_mask_byte0, (list, tuple)) or not cloud_mask_byte0:
        raise ModisHdfError("Cloud_Mask byte grid must be a non-empty 2D array")
    if any(not isinstance(row, (list, tuple)) for row in cloud_mask_byte0):
        raise ModisHdfError("Cloud_Mask byte grid must be two-dimensional")
    width = len(cloud_mask_byte0[0])
    if width == 0 or any(len(row) != width for row in cloud_mask_byte0):
        raise ModisHdfError("Cloud_Mask rows must have a consistent non-zero width")
    expected_rows = geolocation_rows * 5
    minimum_width = geolocation_columns * 5
    if len(cloud_mask_byte0) != expected_rows:
        raise ModisHdfError("Cloud_Mask along-swath dimension is not a 5x geolocation match")
    if not minimum_width <= width <= minimum_width + 4:
        raise ModisHdfError("Cloud_Mask across-swath dimension has an unsupported trailing-pixel count")

    sampled = []
    for geo_row in range(geolocation_rows):
        source_row = geo_row * 5 + 2
        output_row = []
        for geo_column in range(geolocation_columns):
            raw_value = cloud_mask_byte0[source_row][geo_column * 5 + 2]
            if isinstance(raw_value, bool) or not isinstance(raw_value, Integral):
                raise ModisHdfError("Cloud_Mask values must be integers")
            value = int(raw_value)
            if value < 0 or value > 255:
                raise ModisHdfError("Cloud_Mask contains a value outside byte range")
            output_row.append(value)
        sampled.append(output_row)
    return {
        "valid": True,
        "byte0": sampled,
        "rows": geolocation_rows,
        "columns": geolocation_columns,
        "sampling": "center-1km-pixel-3x3-per-5km-cell",
        "source_grid": "native-modis-1km-swath",
        "target_grid": "native-modis-5km-geolocation",
        "georeferenced": True,
        "alignment_status": "sampled-to-native-5km-geolocation",
        "resampled": False,
        "reprojected": False,
        "trailing_across_swath_pixels_dropped": width - minimum_width,
    }


def parse_modis_granule_identity(source_file: str) -> dict[str, str | None]:
    """Parse acquisition identity from the standard MOD35_L2 filename when available."""
    name = Path(source_file).name
    match = re.search(r"\.A(\d{4})(\d{3})\.(\d{4})\.", name)
    if not match:
        return {"granule_id": Path(name).stem, "acquisition_date": None, "acquisition_time_utc": None}
    year, day_of_year, hhmm = match.groups()
    year_number = int(year)
    day_number = int(day_of_year)
    if int(hhmm[:2]) > 23 or int(hhmm[2:]) > 59:
        raise ModisHdfError("Invalid acquisition date/time in MODIS granule filename")
    is_leap_year = year_number % 4 == 0 and (year_number % 100 != 0 or year_number % 400 == 0)
    if day_number < 1 or day_number > (366 if is_leap_year else 365):
        raise ModisHdfError("Invalid day-of-year in MODIS granule filename")
    instant = datetime(year_number, 1, 1, tzinfo=timezone.utc) + timedelta(
        days=day_number - 1, hours=int(hhmm[:2]), minutes=int(hhmm[2:])
    )
    return {
        "granule_id": Path(name).stem,
        "acquisition_date": instant.date().isoformat(),
        "acquisition_time_utc": instant.strftime("%H:%M"),
    }


def build_geolocation_geojson(
    sampled_byte0: list[list[int]],
    latitude: list[list[float]],
    longitude: list[list[float]],
    source_file: str | None = None,
    granule_identity: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """Build a GeoJSON point collection on the native 5-km MODIS swath grid.

    Coordinates are emitted in GeoJSON order (longitude, latitude). These are
    irregular swath sample points, not a projected/regular raster and not
    aligned to NASA GIBS tiles.
    """
    grids = (sampled_byte0, latitude, longitude)
    if any(not isinstance(grid, (list, tuple)) or not grid for grid in grids):
        raise ModisHdfError("Mask, latitude and longitude grids must be non-empty 2D arrays")
    rows = len(sampled_byte0)
    columns = len(sampled_byte0[0]) if sampled_byte0[0] else 0
    if columns == 0:
        raise ModisHdfError("Mask grid must have a non-zero width")
    for grid in grids:
        if len(grid) != rows or any(not isinstance(row, (list, tuple)) or len(row) != columns for row in grid):
            raise ModisHdfError("Mask, latitude and longitude grid dimensions must match")
    features = []
    for row in range(rows):
        for column in range(columns):
            raw_mask_value = sampled_byte0[row][column]
            if isinstance(raw_mask_value, bool) or not isinstance(raw_mask_value, int):
                raise ModisHdfError("Cloud_Mask values must be integers")
            mask_value = raw_mask_value
            try:
                lat = float(latitude[row][column])
                lon = float(longitude[row][column])
            except (TypeError, ValueError) as exc:
                raise ModisHdfError("Geolocation coordinates must be numeric") from exc
            if not 0 <= mask_value <= 255:
                raise ModisHdfError("Cloud_Mask contains a value outside byte range")
            if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                raise ModisHdfError("Geolocation coordinate outside valid WGS84 range")
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "cloud_mask_byte0": mask_value,
                    "cloud_mask_interpretation": decode_cloud_mask_byte0(mask_value),
                    "swath_row": row,
                    "swath_column": column,
                    "grid_resolution_km_at_nadir": 5,
                    "source_file": source_file,
                    "granule_id": (granule_identity or {}).get("granule_id"),
                    "acquisition_date": (granule_identity or {}).get("acquisition_date"),
                    "acquisition_time_utc": (granule_identity or {}).get("acquisition_time_utc"),
                },
            })
    return {
        "type": "FeatureCollection",
        "name": "MOD35_L2_5km_cloud_mask_samples",
        "metadata": {
            "coordinate_reference_system": "OGC:CRS84",
            "grid": "native-modis-5km-swath",
            "geometry_semantics": "sample-points-not-raster-cells",
            "reprojected": False,
            "gibs_aligned": False,
            "feature_count": len(features),
        },
        "features": features,
    }


def convert_hdf4_to_geojson(input_path: str | Path, output_path: str | Path) -> dict[str, Any]:
    """Convert a MOD35_L2 HDF4 granule into native 5-km GeoJSON sample points."""
    import json

    source = Path(input_path)
    destination = Path(output_path)
    if source.resolve() == destination.resolve():
        raise ModisHdfError("Output path must differ from the source HDF4 file")
    mask = read_cloud_mask_byte0(source)
    geolocation = read_geolocation_5km(source)
    sampled = sample_cloud_mask_centers(
        mask["byte0"], geolocation["rows"], geolocation["columns"]
    )
    identity = parse_modis_granule_identity(source.name)
    source_digest = hashlib.sha256()
    with source.open("rb") as source_stream:
        for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
            source_digest.update(chunk)
    source_sha256 = source_digest.hexdigest()
    geojson = build_geolocation_geojson(
        sampled["byte0"], geolocation["latitude"], geolocation["longitude"], source.name, identity
    )
    geojson["metadata"].update({
        "product": "MOD35_L2",
        "sensor": "Terra MODIS",
        **identity,
        "source_file": source.name,
        "source_sha256": source_sha256,
        "source_dataset": "Cloud_Mask",
        "cloud_mask_byte_index": 0,
        "sampling": sampled["sampling"],
        "grid_resolution_km_at_nadir": 5,
        "reprojected": False,
        "gibs_aligned": False,
        "quality_status": "raw-source-values-not-independent-validation",
        "trailing_across_swath_pixels_dropped": sampled["trailing_across_swath_pixels_dropped"],
    })
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        temporary.write_text(json.dumps(geojson, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {
        "valid": True,
        "output_file": str(destination),
        "feature_count": geojson["metadata"]["feature_count"],
        "metadata": geojson["metadata"],
    }
