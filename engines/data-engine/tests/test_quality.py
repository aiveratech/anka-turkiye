import unittest
from datetime import datetime, timedelta, timezone

from anka_data import (
    DataQuality,
    Observation,
    assess_observation_quality,
    assess_observations_quality,
)

UTC = timezone.utc
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def observation(*, observed_at=None, quality=DataQuality.VERIFIED,
                record_id="source-1", longitude=37.0, latitude=39.0):
    return Observation(
        source_id="test-source",
        source_record_id=record_id,
        observed_at=observed_at or NOW - timedelta(minutes=5),
        ingested_at=NOW,
        measurement_type="test.measurement",
        value={"raw": 1},
        unit=None,
        longitude=longitude,
        latitude=latitude,
        quality=quality,
        license_ref="test-terms",
    )


class ObservationQualityTests(unittest.TestCase):
    def test_complete_observation_has_no_findings(self):
        report = assess_observation_quality(observation(), as_of=NOW)
        self.assertEqual(report.assessment, "complete")
        self.assertEqual(report.findings, ())
        self.assertEqual(report.source_quality, "verified")

    def test_missing_traceability_and_location_are_partial(self):
        report = assess_observation_quality(
            observation(record_id=None, longitude=None, latitude=None,
                        quality=DataQuality.UNVERIFIED),
            as_of=NOW,
        )
        self.assertEqual(report.assessment, "partial")
        codes = {finding.code for finding in report.findings}
        self.assertEqual(codes, {
            "missing_source_record_id", "missing_coordinates",
            "source_quality_not_verified",
        })

    def test_stale_observation_is_flagged_without_changing_source_quality(self):
        item = observation(observed_at=NOW - timedelta(days=2),
                           quality=DataQuality.UNVERIFIED)
        report = assess_observation_quality(item, as_of=NOW, max_age_seconds=86400)
        self.assertEqual(report.assessment, "partial")
        self.assertIn("stale_observation", {f.code for f in report.findings})
        self.assertEqual(report.source_quality, "unverified")
        self.assertEqual(item.quality, DataQuality.UNVERIFIED)

    def test_future_observation_beyond_tolerance_is_invalid(self):
        report = assess_observation_quality(
            observation(observed_at=NOW + timedelta(minutes=10)), as_of=NOW
        )
        self.assertEqual(report.assessment, "invalid")
        self.assertIn("future_observation", {f.code for f in report.findings})

    def test_small_future_clock_skew_is_tolerated(self):
        report = assess_observation_quality(
            observation(observed_at=NOW + timedelta(seconds=60)), as_of=NOW
        )
        self.assertEqual(report.assessment, "complete")

    def test_aggregate_counts_and_empty_input(self):
        items = [
            observation(),
            observation(record_id=None),
            observation(observed_at=NOW + timedelta(hours=1)),
        ]
        summary = assess_observations_quality(items, as_of=NOW)
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["assessment_counts"],
                         {"complete": 1, "partial": 1, "invalid": 1})
        self.assertEqual(assess_observations_quality([], as_of=NOW)["total"], 0)

    def test_rejects_naive_as_of_and_invalid_thresholds(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            assess_observation_quality(observation(), as_of=datetime(2026, 12, 18))
        with self.assertRaisesRegex(ValueError, "max_age_seconds"):
            assess_observation_quality(observation(), as_of=NOW, max_age_seconds=-1)
        with self.assertRaisesRegex(ValueError, "future_tolerance_seconds"):
            assess_observation_quality(observation(), as_of=NOW,
                                       future_tolerance_seconds=float("inf"))


if __name__ == "__main__":
    unittest.main()
