import unittest
from datetime import datetime, timezone, timedelta

from anka_data import DataQuality, Observation
from anka_data.fusion import FusionError, correlate_observations


NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


def observation(source, record, lon=37.0, lat=39.0, seconds=0):
    return Observation(
        source_id=source,
        source_record_id=record,
        observed_at=NOW + timedelta(seconds=seconds),
        ingested_at=NOW,
        measurement_type="earthquake" if source == "afad" else "satellite.cloud_mask",
        value={"magnitude": 3.1} if source == "afad" else {"cloud_mask_byte0": 7},
        unit=None,
        longitude=lon,
        latitude=lat,
        quality=DataQuality.UNVERIFIED,
        license_ref="terms-reviewed:test",
    )


class CorrelateObservationsTests(unittest.TestCase):
    def test_links_cross_source_records_in_space_and_time(self):
        result = correlate_observations([
            observation("afad", "e1"),
            observation("modis", "g1", lon=37.01, lat=39.0, seconds=120),
        ])
        self.assertEqual(len(result.links), 1)
        self.assertEqual(len(result.observations), 2)
        self.assertEqual(result.to_dict()["fusion_semantics"],
                         "cross-source-correlation; original observations preserved")

    def test_does_not_link_same_source_or_distant_or_old_records(self):
        result = correlate_observations([
            observation("afad", "e1"),
            observation("afad", "e2", lon=37.001),
            observation("modis", "g1", lon=38.0),
            observation("modis", "g2", seconds=7200),
        ], max_distance_km=25, max_time_delta_seconds=3600)
        self.assertEqual(result.links, ())

    def test_deduplicates_identical_provider_record(self):
        item = observation("afad", "e1")
        result = correlate_observations([item, item])
        self.assertEqual(len(result.observations), 1)
        self.assertEqual(result.duplicate_count, 1)

    def test_rejects_conflicting_duplicate_identity(self):
        with self.assertRaises(FusionError):
            correlate_observations([
                observation("afad", "e1"),
                observation("afad", "e1", lon=38.0),
            ])

    def test_keeps_records_without_coordinates_but_does_not_link(self):
        item = observation("sensor", "s1")
        item = Observation(**{**item.__dict__, "longitude": None, "latitude": None}) if hasattr(item, "__dict__") else Observation(
            source_id=item.source_id, source_record_id=item.source_record_id,
            observed_at=item.observed_at, ingested_at=item.ingested_at,
            measurement_type=item.measurement_type, value=item.value, unit=item.unit,
            longitude=None, latitude=None, quality=item.quality, license_ref=item.license_ref)
        result = correlate_observations([item, observation("afad", "e1")])
        self.assertEqual(len(result.observations), 2)
        self.assertEqual(result.links, ())

    def test_validates_thresholds(self):
        with self.assertRaises(FusionError):
            correlate_observations([], max_distance_km=0)


if __name__ == "__main__":
    unittest.main()
