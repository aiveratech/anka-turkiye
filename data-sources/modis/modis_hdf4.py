"""Minimal MOD35_L2 HDF4 reader; geolocation/reprojection is intentionally separate."""
from __future__ import annotations

from pathlib import Path
from typing import Any


class ModisHdfError(ValueError):
    """Raised when a MOD35_L2 HDF4 file cannot be read safely."""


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
        handle = SD(str(path), SDC.READ)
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
        byte0 = []
        for row in range(rows):
            output_row = []
            for column in range(columns):
                value = int(values[0][row][column])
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
        handle = SD(str(path), SDC.READ)
        arrays = {}
        for name in ("Latitude", "Longitude"):
            try:
                dataset = handle.select(name)
                info = dataset.info()
                dimensions = info[2] if len(info) > 2 else None
                if not isinstance(dimensions, (tuple, list)) or len(dimensions) != 2:
                    raise ModisHdfError(f"{name} SDS must be a two-dimensional 5-km grid")
                values = dataset.get()
                rows, columns = dimensions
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
