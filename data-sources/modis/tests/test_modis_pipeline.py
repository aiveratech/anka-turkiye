import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_modis_pipeline as pipeline


class PipelineTests(unittest.TestCase):
    def test_api_url_requires_https_except_localhost(self):
        self.assertEqual(pipeline._validate_api_url("https://anka.example/"), "https://anka.example")
        self.assertEqual(pipeline._validate_api_url("http://localhost:8000"), "http://localhost:8000")
        for value in ("http://anka.example", "file:///tmp/api", "https://user:pass@anka.example", "https://anka.example/?token=x"):
            with self.subTest(value=value), self.assertRaises(pipeline.PipelineError):
                pipeline._validate_api_url(value)

    def test_post_geojson_requires_checksum_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.geojson"
            path.write_text(json.dumps({"type": "FeatureCollection", "metadata": {}}), encoding="utf-8")
            with self.assertRaisesRegex(pipeline.PipelineError, "checksum"):
                pipeline.post_geojson("http://localhost:8000", path)

    def test_post_geojson_rejects_feature_count_above_api_limit_before_network(self):\n        with tempfile.TemporaryDirectory() as folder:\n            path = Path(folder) / "large.geojson"\n            payload = {"type": "FeatureCollection", "metadata": {"source_sha256": "a" * 64},\n                       "features": [{}] * (pipeline.MAX_API_FEATURES + 1)}\n            path.write_text(json.dumps(payload), encoding="utf-8")\n            with patch("run_modis_pipeline.urlopen") as open_url, \\\n                 self.assertRaisesRegex(pipeline.PipelineError, "spatially bounded"):\n                pipeline.post_geojson("http://localhost:8000", path)\n            open_url.assert_not_called()\n\n    def test_post_geojson_sends_payload_to_granule_endpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "granule.geojson"
            payload = {"type": "FeatureCollection", "metadata": {"source_sha256": "a" * 64}, "features": []}
            path.write_text(json.dumps(payload), encoding="utf-8")
            response = type("Response", (), {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *args: None,
                "read": lambda self: json.dumps({"data": {"stored_count": 0}, "request_id": "test"}).encode(),
            })()
            with patch("run_modis_pipeline.urlopen", return_value=response) as open_url:
                result = pipeline.post_geojson("http://localhost:8000", path)
            self.assertEqual(result["data"]["stored_count"], 0)
            request = open_url.call_args.args[0]
            self.assertTrue(request.full_url.endswith("/sources/modis/granules/ingest"))
            self.assertEqual(request.get_method(), "POST")

    def test_run_pipeline_is_bounded_to_one_discovered_granule(self):
        with tempfile.TemporaryDirectory() as folder:
            fake_metadata = {
                "granule_id": "MOD35_L2.A2026352.0830.061.2026352180000",
                "source_sha256": "b" * 64,
                "quality_status": "raw-source-values-not-independent-validation",
                "reprojected": False,
                "gibs_aligned": False,
            }
            with patch("run_modis_pipeline.discover_granules", return_value=[{"name": "one"}]) as discover, \
                 patch("run_modis_pipeline.download_granule", return_value=Path(folder) / "one.hdf"), \
                 patch("run_modis_pipeline.convert_hdf4_to_geojson", return_value={
                     "metadata": fake_metadata, "feature_count": 2
                 }), \
                 patch("run_modis_pipeline.post_geojson", return_value={"data": {"stored_count": 2}}):
                result = pipeline.run_one_granule(
                    "2026-12-18", "2026-12-18", token="secret",
                    output_dir=folder, api_url="http://localhost:8000"
                )
            self.assertEqual(discover.call_args.kwargs["max_results"], 1)
            self.assertEqual(result["status"], "ingested")
            self.assertEqual(result["feature_count"], 2)
            self.assertFalse(result["gibs_aligned"])


if __name__ == "__main__":
    unittest.main()
