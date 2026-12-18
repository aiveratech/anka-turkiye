"""Opt-in integration test against a real MOD35_L2 HDF4 granule.

Set ANKA_MODIS_TEST_FILE to a local granule path to enable this test.
Without that variable, the regular CI suite skips it intentionally.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile
import unittest

from modis_hdf4 import convert_hdf4_to_geojson


GRANULE_PATH = os.environ.get("ANKA_MODIS_TEST_FILE")


@unittest.skipUnless(GRANULE_PATH, "set ANKA_MODIS_TEST_FILE to a real MOD35_L2 .hdf granule")
class RealModisGranuleIntegrationTests(unittest.TestCase):
    def test_real_granule_converts_to_valid_native_swath_geojson(self):
        source = Path(GRANULE_PATH).expanduser()
        self.assertTrue(source.is_file(), f"MODIS test granule does not exist: {source}")
        self.assertGreater(source.stat().st_size, 0, "MODIS test granule is empty")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "real-mod35-l2.geojson"
            result = convert_hdf4_to_geojson(source, output)

            self.assertTrue(output.is_file())
            self.assertTrue(result["valid"])
            self.assertGreater(result["feature_count"], 0)

            payload = json.loads(output.read_text(encoding="utf-8"))
            metadata = payload["metadata"]
            self.assertEqual(payload["type"], "FeatureCollection")
            self.assertEqual(metadata["product"], "MOD35_L2")
            self.assertEqual(metadata["source_dataset"], "Cloud_Mask")
            self.assertEqual(metadata["coordinate_reference_system"], "OGC:CRS84")
            self.assertEqual(metadata["grid"], "native-modis-5km-swath")
            self.assertFalse(metadata["reprojected"])
            self.assertFalse(metadata["gibs_aligned"])
            self.assertEqual(metadata["feature_count"], len(payload["features"]))

            for feature in payload["features"]:
                coordinates = feature["geometry"]["coordinates"]
                self.assertEqual(feature["geometry"]["type"], "Point")
                self.assertEqual(len(coordinates), 2)
                longitude, latitude = coordinates
                self.assertTrue(math.isfinite(longitude))
                self.assertTrue(math.isfinite(latitude))
                self.assertGreaterEqual(longitude, -180)
                self.assertLessEqual(longitude, 180)
                self.assertGreaterEqual(latitude, -90)
                self.assertLessEqual(latitude, 90)
                mask_value = feature["properties"]["cloud_mask_byte0"]
                self.assertIsInstance(mask_value, int)
                self.assertGreaterEqual(mask_value, 0)
                self.assertLessEqual(mask_value, 255)


if __name__ == "__main__":
    unittest.main()
