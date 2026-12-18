import unittest
from datetime import datetime, timezone

from anka_data import DataValidationError, correlate_observations
from anka_data.adapters import adapt_afad_records, adapt_modis_geojson


INGESTED = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)


class SourceAdapterFusionTests(unittest.TestCase):
    def test_afad_adapter_maps_provider_record_to_canonical_observation(self):
        record = {
            "record_id": "afad-1",
            "observed_at": "2026-12-18T09:59:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 3.2, "depth_km": 8.0, "province": "Sivas"},
            "unit": None,
            "longitude": 37.0,
            "latitude": 39.0,
            "quality": "unverified",
        }
        result = adapt_afad_records([record], ingested_at=INGESTED)
        self.assertEqual(result[0].source_id, "afad-earthquake")
        self.assertEqual(result[0].source_record_id, "afad-1")
        self.assertEqual(result[0].value["province"], "Sivas")

    def test_modis_adapter_maps_native_geojson_point(self):
        payload = {
            "type": "FeatureCollection",
            "metadata": {
                "product": "MOD35_L2",
                "grid": "native-modis-5km-swath",
                "reprojected": False,
                "granule_id": "MOD35_L2.A2026352.0950",
                "acquisition_date": "2026-12-18",
                "acquisition_time_utc": "09:50",
                "sampling": "center-1km-pixel-3x3-per-5km-cell",
                "source_file": "MOD35_L2.A2026352.0950.hdf",
                "source_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            },
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [37.01, 39.0]},
                "properties": {
                    "cloud_mask_byte0": 7, "swath_row": 2, "swath_column": 3,
                    "source_file": "MOD35_L2.A2026352.0950.hdf",
                },
            }],
        }
        result = adapt_modis_geojson(payload, ingested_at=INGESTED)
        self.assertEqual(result[0].source_id, "nasa-modis-mod35-l2")
        self.assertEqual(result[0].source_record_id, "MOD35_L2.A2026352.0950:2:3")
        self.assertEqual(result[0].value["cloud_mask_byte0"], 7)
        self.assertEqual(result[0].value["source_sha256"], "a" * 64)
        self.assertEqual(result[0].observed_at.isoformat(), "2026-12-18T09:50:00+00:00")

    def test_afad_and_modis_records_enter_same_fusion_engine(self):
        afad = adapt_afad_records([{
            "record_id": "afad-1",
            "observed_at": "2026-12-18T09:50:30Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 3.2},
            "longitude": 37.0, "latitude": 39.0,
            "quality": "unverified",
        }], ingested_at=INGESTED)
        modis = adapt_modis_geojson({
            "type": "FeatureCollection",
            "metadata": {
                "product": "MOD35_L2", "grid": "native-modis-5km-swath",
                "reprojected": False, "granule_id": "granule-1",
                "acquisition_date": "2026-12-18", "acquisition_time_utc": "09:50",
            },
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [37.01, 39.0]},
                "properties": {"cloud_mask_byte0": 7, "swath_row": 0, "swath_column": 0},
            }],
        }, ingested_at=INGESTED)
        fused = correlate_observations(afad + modis)
        self.assertEqual(len(fused.observations), 2)
        self.assertEqual(len(fused.links), 1)
        self.assertNotEqual(fused.observations[0].measurement_type,
                            fused.observations[1].measurement_type)

    def test_preserves_modis_cloud_mask_interpretation_as_provenance(self):
        payload = {
            "type": "FeatureCollection",
            "metadata": {
                "product": "MOD35_L2", "grid": "native-modis-5km-swath",
                "reprojected": False, "granule_id": "granule-1",
                "acquisition_date": "2026-12-18", "acquisition_time_utc": "09:50",
            },
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [37.0, 39.0]},
                "properties": {
                    "cloud_mask_byte0": 245, "swath_row": 0, "swath_column": 0,
                    "cloud_mask_interpretation": {
                        "status": "determined", "cloudiness": "probably_clear",
                        "is_independent_validation": False,
                    },
                },
            }],
        }
        observations = adapt_modis_geojson(payload, ingested_at=INGESTED)
        self.assertEqual(observations[0].value["cloud_mask_interpretation"]["cloudiness"], "probably_clear")
        self.assertFalse(observations[0].value["cloud_mask_interpretation"]["is_independent_validation"])

    def test_rejects_malformed_modis_source_sha256(self):
        payload = {
            "type": "FeatureCollection",
            "metadata": {
                "product": "MOD35_L2",
                "grid": "native-modis-5km-swath",
                "reprojected": False,
                "granule_id": "granule-1",
                "acquisition_date": "2026-12-18",
                "acquisition_time_utc": "09:50",
                "source_sha256": "not-a-sha256",
            },
            "features": [],
        }
        with self.assertRaisesRegex(DataValidationError, "source_sha256"):
            adapt_modis_geojson(payload, ingested_at=INGESTED)

    def test_allows_legacy_modis_payload_without_source_sha256(self):
        payload = {
            "type": "FeatureCollection",
            "metadata": {
                "product": "MOD35_L2",
                "grid": "native-modis-5km-swath",
                "reprojected": False,
                "granule_id": "granule-1",
                "acquisition_date": "2026-12-18",
                "acquisition_time_utc": "09:50",
            },
            "features": [],
        }
        self.assertEqual(adapt_modis_geojson(payload, ingested_at=INGESTED), [])

    def test_rejects_reprojected_or_wrong_product_modis_payload(self):
        with self.assertRaises(DataValidationError):
            adapt_modis_geojson({"type": "FeatureCollection", "metadata": {
                "product": "OTHER", "grid": "native-modis-5km-swath",
                "reprojected": False,
            }, "features": []}, ingested_at=INGESTED)

    def test_requires_timezone_aware_ingestion_time(self):
        with self.assertRaises(DataValidationError):
            adapt_afad_records([], ingested_at=datetime(2026, 12, 18, 10, 0))


if __name__ == "__main__":
    unittest.main()
