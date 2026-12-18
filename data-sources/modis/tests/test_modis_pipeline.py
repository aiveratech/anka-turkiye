import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import run_modis_pipeline as pipeline
from turkey_boundary import BoundaryError, _read_url, _validate_boundary, load_turkey_boundary, point_in_turkey


def sample_boundary():
    return {"type": "FeatureCollection", "features": [{
        "type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[
            [25, 35], [45, 35], [45, 43], [25, 43], [25, 35]
        ]]}
    }]}


class PipelineTests(unittest.TestCase):
    def test_turkey_clip_preserves_source_provenance_and_filters_points(self):
        payload = {
            "type": "FeatureCollection",
            "metadata": {"source_sha256": "c" * 64},
            "features": [
                {"type": "Feature", "geometry": {"type": "Point", "coordinates": [37.0, 39.0]}},
                {"type": "Feature", "geometry": {"type": "Point", "coordinates": [10.0, 39.0]}},
            ],
        }
        provenance = {"provider": "geoBoundaries", "administrative_level": "ADM0"}
        clipped = pipeline.clip_geojson_to_turkey(payload, sample_boundary(), provenance)
        self.assertEqual(len(clipped["features"]), 1)
        self.assertEqual(clipped["metadata"]["source_feature_count"], 2)
        self.assertEqual(clipped["metadata"]["source_sha256"], "c" * 64)
        self.assertEqual(clipped["metadata"]["spatial_subset"]["provider"], "geoBoundaries")

    def test_point_in_turkey_respects_polygon_holes(self):
        boundary = {"type": "FeatureCollection", "features": [{
            "type": "Feature", "geometry": {"type": "Polygon", "coordinates": [
                [[25, 35], [45, 35], [45, 43], [25, 43], [25, 35]],
                [[36, 38], [38, 38], [38, 40], [36, 40], [36, 38]],
            ]}
        }]}
        self.assertTrue(point_in_turkey(35.0, 39.0, boundary))
        self.assertFalse(point_in_turkey(37.0, 39.0, boundary))
        self.assertFalse(point_in_turkey(10.0, 39.0, boundary))

    def test_boundary_validation_rejects_malformed_or_out_of_range_rings(self):
        metadata = {"boundaryISO": "TUR", "boundaryType": "ADM0"}
        invalid_geometries = [
            {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {
                "type": "Polygon", "coordinates": [[[25, 35], [45, 35], [45, 43], [25, 43]]]
            }}]},
            {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {
                "type": "Polygon", "coordinates": [[[25, 35], [45, 35], [200, 43], [25, 43], [25, 35]]]
            }}]},
            {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {
                "type": "Polygon", "coordinates": [[[25, 35], ["bad", 35], [45, 43], [25, 43], [25, 35]]]
            }}]},
        ]
        for geometry in invalid_geometries:
            with self.subTest(geometry=geometry), self.assertRaises(BoundaryError):
                _validate_boundary(geometry, metadata)

    def test_boundary_source_rejects_nonstandard_ports_and_credentials(self):
        for url in (
            "https://www.geoboundaries.org:8443/data/snapshots/test.geojson",
            "https://user@www.geoboundaries.org/data/snapshots/test.geojson",
        ):
            with self.subTest(url=url), self.assertRaises(BoundaryError):
                _read_url(url, limit=100)

    def test_turkey_clip_rejects_empty_intersection(self):
        payload = {"features": [{"geometry": {"coordinates": [1.0, 1.0]}}], "metadata": {}}
        with self.assertRaisesRegex(pipeline.PipelineError, "No MODIS sample points"):
            pipeline.clip_geojson_to_turkey(payload, sample_boundary(), {"provider": "geoBoundaries"})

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

    def test_post_geojson_rejects_feature_count_above_api_limit_before_network(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "large.geojson"
            payload = {
                "type": "FeatureCollection",
                "metadata": {"source_sha256": "a" * 64},
                "features": [{}] * (pipeline.MAX_API_FEATURES + 1),
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            with patch("run_modis_pipeline.urlopen") as open_url:
                with self.assertRaisesRegex(pipeline.PipelineError, "spatially bounded"):
                    pipeline.post_geojson("http://localhost:8000", path)
            open_url.assert_not_called()

    def test_post_geojson_sends_payload_to_granule_endpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "granule.geojson"
            payload = {
                "type": "FeatureCollection",
                "metadata": {"source_sha256": "a" * 64},
                "features": [{"type": "Feature"}],
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            response = type("Response", (), {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *args: None,
                "read": lambda self: json.dumps({"data": {"stored_count": 1}, "request_id": "test"}).encode(),
            })()
            with patch("run_modis_pipeline.urlopen", return_value=response) as open_url:
                result = pipeline.post_geojson("http://localhost:8000", path)
            self.assertEqual(result["data"]["stored_count"], 1)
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

            def fake_convert(_source, destination):
                destination = Path(destination)
                destination.parent.mkdir(parents=True, exist_ok=True)
                payload = {
                    "type": "FeatureCollection",
                    "metadata": fake_metadata,
                    "features": [
                        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [37.0, 39.0]}},
                        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [38.0, 40.0]}},
                        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [10.0, 39.0]}},
                    ],
                }
                destination.write_text(json.dumps(payload), encoding="utf-8")
                return {"metadata": fake_metadata, "feature_count": 3}

            provenance = {"provider": "geoBoundaries", "administrative_level": "ADM0"}
            with patch("run_modis_pipeline.load_turkey_boundary", return_value=(sample_boundary(), provenance)):
                with patch("run_modis_pipeline.discover_granules", return_value=[{"name": "one"}]) as discover:
                    with patch("run_modis_pipeline.download_granule", return_value=Path(folder) / "one.hdf"):
                        with patch("run_modis_pipeline.convert_hdf4_to_geojson", side_effect=fake_convert):
                            with patch("run_modis_pipeline.post_geojson", return_value={"data": {"stored_count": 2}}):
                                result = pipeline.run_one_granule(
                                    "2026-12-18", "2026-12-18", token="secret",
                                    output_dir=folder, api_url="http://localhost:8000"
                                )
            self.assertEqual(discover.call_args.kwargs["max_results"], 1)
            self.assertEqual(result["status"], "ingested")
            self.assertEqual(result["feature_count"], 2)
            self.assertEqual(result["source_feature_count"], 3)
            self.assertFalse(result["gibs_aligned"])

    def test_boundary_cache_hash_and_freshness_are_verified(self):
        metadata = {
            "boundaryISO": "TUR",
            "boundaryType": "ADM0",
            "boundaryID": "TUR-ADM0-test",
            "simplifiedGeometryGeoJSON": "https://www.geoboundaries.org/data/snapshots/test.geojson",
        }
        geometry = sample_boundary()
        with tempfile.TemporaryDirectory() as folder:
            with patch("turkey_boundary._read_url", side_effect=[
                json.dumps(metadata).encode(),
                json.dumps(geometry).encode(),
            ]) as read_url:
                first, provenance = load_turkey_boundary(folder)
                self.assertEqual(provenance["provider"], "geoBoundaries")
                self.assertEqual(len(provenance["geometry_sha256"]), 64)
                second, _ = load_turkey_boundary(folder)
                self.assertEqual(first, second)
                self.assertEqual(read_url.call_count, 2)

            geometry_path = Path(folder) / "geoBoundaries-TUR-ADM0_simplified.geojson"
            geometry_path.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
            with patch("turkey_boundary._read_url", side_effect=[
                json.dumps(metadata).encode(),
                json.dumps(geometry).encode(),
            ]) as read_url:
                refreshed, _ = load_turkey_boundary(folder)
                self.assertEqual(refreshed, geometry)
                self.assertEqual(read_url.call_count, 2)

    def test_boundary_cache_expiry_and_future_timestamp_force_refresh(self):
        metadata = {
            "boundaryISO": "TUR",
            "boundaryType": "ADM0",
            "boundaryID": "TUR-ADM0-test",
            "simplifiedGeometryGeoJSON": "https://www.geoboundaries.org/data/snapshots/test.geojson",
        }
        geometry = sample_boundary()
        with tempfile.TemporaryDirectory() as folder:
            with patch("turkey_boundary._read_url", side_effect=[
                json.dumps(metadata).encode(), json.dumps(geometry).encode()
            ]):
                load_turkey_boundary(folder)

            metadata_path = Path(folder) / "geoBoundaries-TUR-ADM0.metadata.json"
            for cached_at in (
                (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(),
                (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            ):
                with self.subTest(cached_at=cached_at):
                    record = json.loads(metadata_path.read_text(encoding="utf-8"))
                    record["cached_at"] = cached_at
                    metadata_path.write_text(json.dumps(record), encoding="utf-8")
                    with patch("turkey_boundary._read_url", side_effect=[
                        json.dumps(metadata).encode(), json.dumps(geometry).encode()
                    ]) as read_url:
                        refreshed, provenance = load_turkey_boundary(folder)
                    self.assertEqual(refreshed, geometry)
                    self.assertEqual(read_url.call_count, 2)
                    self.assertEqual(provenance["cache_max_age_days"], 30)


if __name__ == "__main__":
    unittest.main()
