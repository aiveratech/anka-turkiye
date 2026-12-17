import unittest
from datetime import datetime, timezone

from anka_data import (
    DataQuality,
    DataValidationError,
    SourceMetadata,
    normalize_observation,
)

UTC = timezone.utc
SOURCE = SourceMetadata(
    source_id="test-provider",
    display_name="Test Provider",
    license_ref="terms-reviewed:test",
    attribution="Test Provider",
    terms_url="https://example.invalid/terms",
)
INGESTED = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


class NormalizeObservationTests(unittest.TestCase):
    def test_normalizes_timestamp_and_geojson_geometry(self):
        result = normalize_observation(
            {
                "record_id": 42,
                "observed_at": "2026-12-17T14:00:00+02:00",
                "measurement_type": "earthquake.magnitude",
                "value": 4.2,
                "unit": "Mw",
                "longitude": "35.0",
                "latitude": "39.0",
                "quality": "verified",
            },
            SOURCE,
            ingested_at=INGESTED,
        )
        serialized = result.to_dict()
        self.assertEqual(serialized["source_id"], "test-provider")
        self.assertEqual(serialized["source_record_id"], "42")
        self.assertEqual(serialized["observed_at"], "2026-12-17T12:00:00Z")
        self.assertEqual(
            serialized["geometry"],
            {"type": "Point", "coordinates": [35.0, 39.0]},
        )
        self.assertEqual(result.quality, DataQuality.VERIFIED)

    def test_preserves_structured_earthquake_value(self):
        result = normalize_observation(
            {
                "record_id": "afad-1",
                "observed_at": "2026-12-17T12:00:00Z",
                "measurement_type": "earthquake",
                "value": {"magnitude": 4.1, "depth_km": 7.5, "province": "Sivas"},
            },
            SOURCE,
            ingested_at=INGESTED,
        )
        self.assertEqual(result.to_dict()["value"]["province"], "Sivas")

    def test_requires_timezone_aware_timestamps(self):
        with self.assertRaises(DataValidationError):
            normalize_observation(
                {
                    "observed_at": "2026-12-17T12:00:00",
                    "measurement_type": "air.pm25",
                    "value": 12,
                },
                SOURCE,
                ingested_at=INGESTED,
            )

    def test_requires_coordinates_as_a_pair(self):
        with self.assertRaises(DataValidationError):
            normalize_observation(
                {
                    "observed_at": "2026-12-17T12:00:00Z",
                    "measurement_type": "air.pm25",
                    "value": 12,
                    "longitude": 35,
                },
                SOURCE,
                ingested_at=INGESTED,
            )

    def test_rejects_invalid_coordinate_range_and_infinite_values(self):
        base = {
            "observed_at": "2026-12-17T12:00:00Z",
            "measurement_type": "air.pm25",
            "value": 12,
        }
        for extra in ({"longitude": 190, "latitude": 0}, {"value": float("inf")}):
            with self.subTest(extra=extra), self.assertRaises(DataValidationError):
                normalize_observation({**base, **extra}, SOURCE, ingested_at=INGESTED)

    def test_rejects_unknown_quality_state(self):
        with self.assertRaises(DataValidationError):
            normalize_observation(
                {
                    "observed_at": "2026-12-17T12:00:00Z",
                    "measurement_type": "air.pm25",
                    "value": 12,
                    "quality": "certain",
                },
                SOURCE,
                ingested_at=INGESTED,
            )

    def test_serialization_keeps_non_geospatial_observations_without_fake_geometry(self):
        result = normalize_observation(
            {
                "observed_at": "2026-12-17T12:00:00Z",
                "measurement_type": "system.status",
                "value": "operational",
            },
            SOURCE,
            ingested_at=INGESTED,
        )
        self.assertIsNone(result.to_dict()["geometry"])


if __name__ == "__main__":
    unittest.main()
