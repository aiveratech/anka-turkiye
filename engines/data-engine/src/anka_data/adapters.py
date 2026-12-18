"""Adapters that map AFAD and MODIS payloads into canonical observations.

Provider-specific parsing stays at the boundary. The Data Engine receives
source-aware Observation instances and does not reinterpret scientific values.
"""
from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Mapping

from .models import Observation, SourceMetadata
from .normalize import DataValidationError, normalize_observation


AFAD_METADATA = SourceMetadata(
    source_id="afad-earthquake",
    display_name="AFAD Deprem Dairesi Başkanlığı",
    license_ref="AFAD kullanım koşulları / atıf gereklilikleri; doğrulanmış lisans kaydı bekleniyor",
    attribution="Kaynak: T.C. İçişleri Bakanlığı AFAD, Deprem Dairesi Başkanlığı",
    terms_url="https://deprem.afad.gov.tr/event-service",
)

MODIS_METADATA = SourceMetadata(
    source_id="nasa-modis-mod35-l2",
    display_name="NASA Terra MODIS MOD35_L2",
    license_ref="NASA Earthdata data-use and attribution terms; product-specific terms must be reviewed",
    attribution="Source: NASA Terra MODIS MOD35_L2",
    terms_url="https://ladsweb.modaps.eosdis.nasa.gov/",
)


def _ingestion_time(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise DataValidationError("ingested_at must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def adapt_afad_records(
    records: list[Mapping[str, Any]], *, ingested_at: datetime
) -> list[Observation]:
    """Convert normalized AFAD adapter records into canonical observations."""
    instant = _ingestion_time(ingested_at)
    if not isinstance(records, list):
        raise DataValidationError("AFAD records must be a list")
    observations = []
    for record in records:
        observations.append(
            normalize_observation(record, AFAD_METADATA, ingested_at=instant)
        )
    return observations


def adapt_modis_geojson(
    payload: Mapping[str, Any], *, ingested_at: datetime
) -> list[Observation]:
    """Convert native MODIS 5-km swath GeoJSON points to observations.

    MODIS granule filenames provide acquisition time only to minute
    precision. That granule-level timestamp is retained as the observed time;
    this adapter does not claim per-pixel acquisition timing.
    """
    instant = _ingestion_time(ingested_at)
    if not isinstance(payload, Mapping) or payload.get("type") != "FeatureCollection":
        raise DataValidationError("MODIS payload must be a GeoJSON FeatureCollection")
    metadata = payload.get("metadata")
    if not isinstance(metadata, Mapping):
        raise DataValidationError("MODIS GeoJSON metadata is required")
    if metadata.get("product") != "MOD35_L2":
        raise DataValidationError("unsupported MODIS product; expected MOD35_L2")
    if metadata.get("grid") != "native-modis-5km-swath":
        raise DataValidationError("MODIS payload must retain its native 5-km swath grid")
    if metadata.get("reprojected") is not False:
        raise DataValidationError("unexpected MODIS reprojection status")
    acquisition_date = metadata.get("acquisition_date")
    acquisition_time = metadata.get("acquisition_time_utc")
    if not isinstance(acquisition_date, str) or not isinstance(acquisition_time, str):
        raise DataValidationError("MODIS acquisition date and UTC time are required")
    try:
        observed_at = datetime.strptime(
            f"{acquisition_date}T{acquisition_time}", "%Y-%m-%dT%H:%M"
        ).replace(tzinfo=timezone.utc)
    except ValueError as error:
        raise DataValidationError("MODIS acquisition timestamp is invalid") from error

    features = payload.get("features")
    if not isinstance(features, list):
        raise DataValidationError("MODIS features must be a list")
    observations = []
    granule_id = metadata.get("granule_id")
    if not isinstance(granule_id, str) or not granule_id.strip():
        raise DataValidationError("MODIS granule_id is required")
    source_sha256 = metadata.get("source_sha256")
    if source_sha256 is not None and (
        not isinstance(source_sha256, str)
        or re.fullmatch(r"[0-9a-fA-F]{64}", source_sha256) is None
    ):
        raise DataValidationError("MODIS source_sha256 must be a 64-character hexadecimal SHA-256 digest")

    for index, feature in enumerate(features):
        if not isinstance(feature, Mapping) or feature.get("type") != "Feature":
            raise DataValidationError(f"MODIS feature {index} is invalid")
        geometry = feature.get("geometry")
        if not isinstance(geometry, Mapping) or geometry.get("type") != "Point":
            raise DataValidationError(f"MODIS feature {index} must have Point geometry")
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, (list, tuple)) or len(coordinates) != 2:
            raise DataValidationError(f"MODIS feature {index} coordinates are invalid")
        properties = feature.get("properties")
        if not isinstance(properties, Mapping):
            raise DataValidationError(f"MODIS feature {index} properties are required")
        mask_value = properties.get("cloud_mask_byte0")
        row, column = properties.get("swath_row"), properties.get("swath_column")
        if isinstance(mask_value, bool) or not isinstance(mask_value, int) or not 0 <= mask_value <= 255:
            raise DataValidationError(f"MODIS feature {index} cloud mask byte is invalid")
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in (row, column)):
            raise DataValidationError(f"MODIS feature {index} swath indices are invalid")
        record = {
            "record_id": f"{granule_id}:{row}:{column}",
            "observed_at": observed_at,
            "measurement_type": "satellite.cloud_mask.byte0",
            "value": {
                "cloud_mask_byte0": mask_value,
                "cloud_mask_interpretation": properties.get("cloud_mask_interpretation"),
                "swath_row": row,
                "swath_column": column,
                "grid": "native-modis-5km-swath",
                "granule_id": granule_id,
                "source_file": properties.get("source_file") or metadata.get("source_file"),
                "source_sha256": metadata.get("source_sha256"),
                "sampling": metadata.get("sampling"),
                "quality_status": metadata.get("quality_status", "raw-source-values-not-independent-validation"),
                "spatial_subset": metadata.get("spatial_subset"),
            },
            "unit": "byte",
            "longitude": coordinates[0],
            "latitude": coordinates[1],
            "quality": "unverified",
        }
        observations.append(
            normalize_observation(record, MODIS_METADATA, ingested_at=instant)
        )
    return observations
