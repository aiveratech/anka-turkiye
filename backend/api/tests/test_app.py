import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from anka_api.app import app, _observations, _source_granules, _ingestion_runs, _lock
from afad_source import AfadSourceError


class ApiApplicationTests(unittest.TestCase):
    def setUp(self):
        self.ingestion_token_patch = patch.dict(os.environ, {"ANKA_INGESTION_TOKEN": "test-ingestion-token"})
        self.ingestion_token_patch.start()
        with _lock:
            _observations.clear()
            _source_granules.clear()
            _ingestion_runs.clear()
        self.client = TestClient(app)

    def tearDown(self):
        self.ingestion_token_patch.stop()

    def source(self):
        return {
            "source_id": "test-source",
            "display_name": "Test Source",
            "license_ref": "test-license",
            "attribution": "Test attribution",
        }

    def create_event(self, record_id, date, province, magnitude, depth=8.0):
        return self.client.post("/observations", json={
            "source": self.source(),
            "record_id": record_id,
            "observed_at": date,
            "measurement_type": "earthquake",
            "value": {"magnitude": magnitude, "depth_km": depth, "province": province},
            "longitude": 36.0,
            "latitude": 39.0,
        })

    def test_health_and_request_id(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn(response.json()["status"], {"healthy", "degraded"})
        self.assertTrue(response.headers.get("X-Request-ID"))

    def test_health_is_degraded_when_database_is_not_configured(self):
        app.state.database_status = "not_configured"
        app.state.repository = None
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "degraded")
        self.assertEqual(response.json()["database"], "not_configured")
        self.assertFalse(response.json()["database_configured"])

    def test_readiness_returns_503_without_database(self):
        app.state.database_status = "not_configured"
        app.state.repository = None
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "not_ready")
        self.assertEqual(response.json()["database"], "not_configured")

    @patch("anka_api.app.asyncpg.create_pool", new_callable=AsyncMock)
    def test_lifespan_marks_database_unavailable_when_pool_creation_fails(self, create_pool):
        create_pool.side_effect = OSError("database unavailable")
        with patch.dict("os.environ", {"DATABASE_URL": "postgresql://test"}):
            with TestClient(app) as client:
                self.assertEqual(app.state.database_status, "unavailable")
                health = client.get("/health")
                self.assertEqual(health.json()["status"], "degraded")
                self.assertEqual(health.json()["database"], "unavailable")
                ready = client.get("/ready")
                self.assertEqual(ready.status_code, 503)

    @patch("anka_api.app.asyncpg.create_pool", new_callable=AsyncMock)
    def test_readiness_checks_database_connection(self, create_pool):
        connection = AsyncMock()
        connection.fetchval.return_value = 1
        class AcquireContext:
            async def __aenter__(self):
                return connection
            async def __aexit__(self, exc_type, exc, traceback):
                return False
        pool = MagicMock()
        pool.acquire.return_value = AcquireContext()
        pool.close = AsyncMock()
        create_pool.return_value = pool
        with patch.dict("os.environ", {"DATABASE_URL": "postgresql://test"}):
            with TestClient(app) as client:
                response = client.get("/ready")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ready")
        self.assertEqual(response.json()["database"], "connected")


    def modis_geojson(self, granule_id="MOD35_L2.A2026352.1010.061.test"):
        return {
            "type": "FeatureCollection",
            "metadata": {
                "product": "MOD35_L2",
                "grid": "native-modis-5km-swath",
                "reprojected": False,
                "granule_id": granule_id,
                "acquisition_date": "2026-12-18",
                "acquisition_time_utc": "10:10",
                "source_file": granule_id + ".hdf",
                "sampling": "center-1km-pixel-3x3-per-5km-cell",
                "quality_status": "raw-source-values-not-independent-validation",
                "source_sha256": "a" * 64,
            },
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [37.0, 39.0]},
                "properties": {"cloud_mask_byte0": 127, "swath_row": 0, "swath_column": 0},
            }],
        }

    def test_modis_granule_geojson_ingestion(self):
        response = self.client.post("/sources/modis/granules/ingest", json=self.modis_geojson())
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()["data"]
        self.assertEqual(data["source_id"], "nasa-modis-mod35-l2")
        self.assertEqual(data["stored_count"], 1)
        self.assertEqual(data["quality"], "unverified")
        self.assertEqual(data["manifest_status"], "recorded")
        self.assertEqual(data["source_sha256"], "a" * 64)
        manifest = self.client.get(
            f"/sources/{data['source_id']}/granules/{data['granule_id']}"
        )
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.json()["data"]["source_sha256"], "a" * 64)
        self.assertEqual(manifest.json()["data"]["feature_count"], 1)
        self.assertEqual(manifest.json()["data"]["conversion_metadata"]["reprojected"], False)
        listing = self.client.get("/observations?source_id=nasa-modis-mod35-l2")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["count"], 1)
        observation = listing.json()["data"][0]
        self.assertEqual(observation["source_record_id"], data["granule_id"] + ":0:0")
        self.assertEqual(observation["value"]["cloud_mask_byte0"], 127)


    def test_modis_ingestion_requires_checksum_before_storing_observations(self):
        payload = self.modis_geojson()
        payload["metadata"].pop("source_sha256")
        response = self.client.post("/sources/modis/granules/ingest", json=payload)
        self.assertEqual(response.status_code, 422)
        listing = self.client.get("/observations?source_id=nasa-modis-mod35-l2")
        self.assertEqual(listing.json()["count"], 0)

    def test_modis_granule_rejects_changed_source_checksum(self):
        first = self.modis_geojson()
        response = self.client.post("/sources/modis/granules/ingest", json=first)
        self.assertEqual(response.status_code, 201)
        changed = self.modis_geojson()
        changed["metadata"]["source_sha256"] = "b" * 64
        conflict = self.client.post("/sources/modis/granules/ingest", json=changed)
        self.assertEqual(conflict.status_code, 409)
        listing = self.client.get("/observations?source_id=nasa-modis-mod35-l2")
        self.assertEqual(listing.json()["count"], 1)
        manifest = self.client.get(
            "/sources/nasa-modis-mod35-l2/granules/MOD35_L2.A2026352.1010.061.test"
        )
        self.assertEqual(manifest.json()["data"]["source_sha256"], "a" * 64)

    def test_modis_granule_ingestion_rejects_wrong_product(self):
        payload = self.modis_geojson()
        payload["metadata"]["product"] = "MOD06_L2"
        response = self.client.post("/sources/modis/granules/ingest", json=payload)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "http_error")

    def test_modis_granule_ingestion_rejects_empty_and_oversized_payloads(self):
        self.assertEqual(
            self.client.post("/sources/modis/granules/ingest", json={"features": []}).status_code,
            422,
        )
        oversized = {"features": [{}] * 10001}
        self.assertEqual(
            self.client.post("/sources/modis/granules/ingest", json=oversized).status_code,
            413,
        )

    def test_create_and_filter_observation(self):
        response = self.client.post("/observations", json={
            "source": self.source(), "record_id": "r-1",
            "observed_at": "2026-12-17T10:00:00+03:00",
            "measurement_type": "earthquake_magnitude", "value": 4.2,
            "quality": "unverified", "longitude": 36.0, "latitude": 39.0,
        })
        self.assertEqual(response.status_code, 201)
        body = response.json()["data"]
        self.assertEqual(body["source_id"], "test-source")
        self.assertEqual(body["geometry"]["coordinates"], [36.0, 39.0])
        self.assertEqual(body["observed_at"], "2026-12-17T07:00:00Z")
        listing = self.client.get("/observations?source_id=test-source")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["count"], 1)

    def test_invalid_timestamp_is_rejected(self):
        response = self.client.post("/observations", json={
            "source": self.source(), "observed_at": "2026-12-17T10:00:00",
            "measurement_type": "temperature", "value": 12,
        })
        self.assertEqual(response.status_code, 422)

    def test_extra_fields_rejected(self):
        payload = {
            "source": self.source(), "observed_at": "2026-12-17T10:00:00Z",
            "measurement_type": "temperature", "value": 12, "unexpected": True,
        }
        self.assertEqual(self.client.post("/observations", json=payload).status_code, 422)

    def test_limit_is_bounded(self):
        self.assertEqual(self.client.get("/observations?limit=900").status_code, 422)

    def test_duplicate_memory_ingestion_is_idempotent(self):
        self.create_event("same-id", "2026-12-17T10:00:00Z", "Sivas", 3.1)
        self.create_event("same-id", "2026-12-17T10:00:00Z", "Sivas", 3.4)
        self.assertEqual(len(_observations), 1)
        self.assertEqual(_observations[0]["value"]["magnitude"], 3.4)

    def test_server_side_date_province_and_magnitude_filters(self):
        self.create_event("sivas-1", "2026-12-16T10:00:00Z", "Sivas", 3.2)
        self.create_event("ankara-1", "2026-12-17T10:00:00Z", "Ankara", 4.1)
        response = self.client.get(
            "/observations?measurement_type=earthquake&observed_from=2026-12-17T00:00:00Z"
            "&province=Ankara&min_magnitude=4"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["data"][0]["value"]["province"], "Ankara")

    def test_date_filter_applies_to_non_earthquake_observations(self):
        self.client.post("/observations", json={
            "source": self.source(), "record_id": "air-old",
            "observed_at": "2026-12-16T10:00:00Z",
            "measurement_type": "air.pm25", "value": 12,
        })
        self.client.post("/observations", json={
            "source": self.source(), "record_id": "air-new",
            "observed_at": "2026-12-17T10:00:00Z",
            "measurement_type": "air.pm25", "value": 18,
        })
        response = self.client.get(
            "/observations?measurement_type=air.pm25&observed_from=2026-12-17T00:00:00Z"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["data"][0]["source_record_id"], "air-new")

    def test_afad_archive_coverage_reports_only_afad_stored_records(self):
        afad_source = self.source()
        afad_source["source_id"] = "afad-earthquake"
        self.client.post("/observations", json={
            "source": afad_source,
            "record_id": "coverage-event-1",
            "observed_at": "2026-12-17T10:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 3.8, "province": "Sivas"},
        })
        self.client.post("/observations", json={
            "source": self.source(),
            "record_id": "other-source-event",
            "observed_at": "2026-12-17T11:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 4.1, "province": "Ankara"},
        })
        response = self.client.get("/sources/afad/earthquakes/coverage")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["data"]["record_count"], 1)
        self.assertEqual(payload["data"]["province_count"], 1)
        self.assertEqual(payload["data"]["oldest_observed_at"], "2026-12-17T10:00:00Z")
        self.assertEqual(payload["data"]["newest_observed_at"], "2026-12-17T10:00:00Z")
        self.assertEqual(payload["coverage_status"], "stored_records_only")
        self.assertIn("eksiksizliğini garanti etmez", payload["notice"])

    def test_invalid_date_range_is_rejected(self):
        response = self.client.get(
            "/observations?observed_from=2026-12-18T00:00:00Z&observed_to=2026-12-17T00:00:00Z"
        )
        self.assertEqual(response.status_code, 422)

    def test_earthquake_daily_timeline_groups_utc_days(self):
        self.create_event("sivas-1", "2026-12-17T01:00:00Z", "Sivas", 3.2, 6)
        self.create_event("sivas-2", "2026-12-17T23:00:00Z", "Sivas", 4.1, 10)
        self.create_event("ankara-1", "2026-12-18T00:30:00Z", "Ankara", 2.5, 12)
        response = self.client.get("/analytics/earthquakes/timeline")
        self.assertEqual(response.status_code, 200)
        rows = response.json()["data"]
        self.assertEqual([row["date"] for row in rows], ["2026-12-17", "2026-12-18"])
        self.assertEqual(rows[0]["event_count"], 2)
        self.assertEqual(rows[0]["max_magnitude"], 4.1)
        self.assertEqual(rows[0]["avg_depth_km"], 8.0)
        self.assertEqual(rows[1]["event_count"], 1)
        self.assertIn("eksiksizliğini", response.json()["notice"])

    def test_earthquake_timeline_respects_date_range(self):
        self.create_event("old", "2026-12-16T23:59:59Z", "Sivas", 3.0)
        self.create_event("new", "2026-12-17T00:00:00Z", "Sivas", 3.5)
        response = self.client.get(
            "/analytics/earthquakes/timeline?observed_from=2026-12-17T00:00:00Z"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["data"][0]["date"], "2026-12-17")

    def test_earthquake_density_groups_only_source_coordinates(self):
        afad = self.source()
        afad["source_id"] = "afad-earthquake"
        self.client.post("/observations", json={
            "source": afad, "record_id": "density-1",
            "observed_at": "2026-12-17T10:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 3.2, "depth_km": 8, "province": "Sivas"},
            "longitude": 36.01, "latitude": 39.01,
        })
        self.client.post("/observations", json={
            "source": afad, "record_id": "density-2",
            "observed_at": "2026-12-17T11:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 4.1, "depth_km": 10, "province": "Sivas"},
            "longitude": 36.02, "latitude": 39.02,
        })
        self.client.post("/observations", json={
            "source": self.source(), "record_id": "density-other-source",
            "observed_at": "2026-12-17T12:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 5.0, "depth_km": 4, "province": "Ankara"},
            "longitude": 36.03, "latitude": 39.03,
        })
        response = self.client.get("/analytics/earthquakes/density?grid_size_m=10000")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["data"][0]["event_count"], 2)
        self.assertEqual(body["data"][0]["max_magnitude"], 4.1)
        self.assertIn("tahmin haritası değildir", body["notice"])

    def test_earthquake_density_respects_location_magnitude_and_depth_filters(self):
        afad = self.source()
        afad["source_id"] = "afad-earthquake"
        for record_id, province, magnitude, depth in (
            ("density-sivas-low", "Sivas", 3.2, 12),
            ("density-sivas-match", "Sivas", 4.2, 8),
            ("density-ankara", "Ankara", 5.0, 6),
        ):
            self.client.post("/observations", json={
                "source": afad, "record_id": record_id,
                "observed_at": "2026-12-17T10:00:00Z",
                "measurement_type": "earthquake",
                "value": {"magnitude": magnitude, "depth_km": depth, "province": province},
                "longitude": 36.01, "latitude": 39.01,
            })
        response = self.client.get(
            "/analytics/earthquakes/density?location_query=Sivas&min_magnitude=4"
            "&max_magnitude=4.5&min_depth_km=5&max_depth_km=10"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"][0]["event_count"], 1)
        self.assertEqual(response.json()["data"][0]["max_magnitude"], 4.2)

    def test_earthquake_density_rejects_inverted_filter_ranges(self):
        response = self.client.get(
            "/analytics/earthquakes/density?min_magnitude=5&max_magnitude=4"
        )
        self.assertEqual(response.status_code, 422)

    def test_earthquake_density_rejects_invalid_grid_size(self):
        response = self.client.get("/analytics/earthquakes/density?grid_size_m=1")
        self.assertEqual(response.status_code, 422)

    def test_province_analytics(self):
        self.create_event("sivas-1", "2026-12-16T10:00:00Z", "Sivas", 3.0, 6)
        self.create_event("sivas-2", "2026-12-17T10:00:00Z", "Sivas", 4.0, 10)
        self.create_event("ankara-1", "2026-12-17T11:00:00Z", "Ankara", 2.5, 12)
        response = self.client.get("/analytics/earthquakes/by-province")
        self.assertEqual(response.status_code, 200)
        rows = {row["province"]: row for row in response.json()["data"]}
        self.assertEqual(rows["Sivas"]["event_count"], 2)
        self.assertEqual(rows["Sivas"]["max_magnitude"], 4.0)
        self.assertEqual(rows["Sivas"]["avg_depth_km"], 8.0)

    def test_province_comparison_timeline_groups_selected_provinces_by_utc_day(self):
        self.create_event("sivas-day-1", "2026-12-16T10:00:00Z", "Sivas", 3.0, 6)
        self.create_event("sivas-day-2", "2026-12-16T13:00:00Z", "Sivas", 4.0, 10)
        self.create_event("ankara-day-1", "2026-12-17T01:00:00Z", "Ankara", 2.5, 12)
        self.create_event("izmir-excluded", "2026-12-17T02:00:00Z", "İzmir", 3.1, 8)
        response = self.client.get(
            "/analytics/earthquakes/province-comparison/timeline?provinces=Sivas,Ankara"
        )
        self.assertEqual(response.status_code, 200)
        rows = response.json()["data"]
        self.assertEqual(
            rows,
            [
                {"province": "Sivas", "date": "2026-12-16", "event_count": 2},
                {"province": "Ankara", "date": "2026-12-17", "event_count": 1},
            ],
        )
        self.assertIn("risk tahmini değildir", response.json()["notice"])

    def test_province_comparison_timeline_respects_location_query(self):
        self.create_event("sivas-merkez", "2026-12-16T10:00:00Z", "Sivas", 3.5, 8)
        self.create_event("sivas-gurun", "2026-12-16T11:00:00Z", "Sivas", 3.8, 9)
        with _lock:
            for item in _observations:
                if item.get("source_record_id") == "sivas-merkez":
                    item["value"]["district"] = "Merkez"
                    item["value"]["location"] = "Sivas Merkez"
                elif item.get("source_record_id") == "sivas-gurun":
                    item["value"]["district"] = "Gürün"
                    item["value"]["location"] = "Gürün"
        response = self.client.get(
            "/analytics/earthquakes/province-comparison/timeline"
            "?provinces=Sivas&location_query=Merkez"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["data"],
            [{"province": "Sivas", "date": "2026-12-16", "event_count": 1}],
        )

    def test_province_comparison_timeline_respects_magnitude_and_depth_filters(self):
        self.create_event("sivas-low", "2026-12-16T10:00:00Z", "Sivas", 2.1, 4)
        self.create_event("sivas-match", "2026-12-16T13:00:00Z", "Sivas", 4.2, 12)
        self.create_event("sivas-deep", "2026-12-16T15:00:00Z", "Sivas", 4.8, 40)
        response = self.client.get(
            "/analytics/earthquakes/province-comparison/timeline"
            "?provinces=Sivas&min_magnitude=4&max_magnitude=5"
            "&min_depth_km=10&max_depth_km=20"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["data"],
            [{"province": "Sivas", "date": "2026-12-16", "event_count": 1}],
        )

    def test_province_comparison_timeline_rejects_inverted_magnitude_range(self):
        response = self.client.get(
            "/analytics/earthquakes/province-comparison/timeline"
            "?provinces=Sivas&min_magnitude=5&max_magnitude=3"
        )
        self.assertEqual(response.status_code, 422)

    def test_province_comparison_timeline_rejects_inverted_depth_range(self):
        response = self.client.get(
            "/analytics/earthquakes/province-comparison/timeline"
            "?provinces=Sivas&min_depth_km=30&max_depth_km=10"
        )
        self.assertEqual(response.status_code, 422)

    def test_province_comparison_timeline_rejects_more_than_five_provinces(self):
        response = self.client.get(
            "/analytics/earthquakes/province-comparison/timeline?provinces=A,B,C,D,E,F"
        )
        self.assertEqual(response.status_code, 422)

    def test_province_detail_returns_summary_and_daily_timeline(self):
        self.create_event("sivas-detail-1", "2026-12-16T10:00:00Z", "Sivas", 3.0, 6)
        self.create_event("sivas-detail-2", "2026-12-16T13:00:00Z", "Sivas", 4.2, 10)
        self.create_event("ankara-detail-1", "2026-12-16T14:00:00Z", "Ankara", 5.1, 5)
        response = self.client.get("/analytics/earthquakes/province/Sivas")
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["province"], "Sivas")
        self.assertEqual(data["summary"]["event_count"], 2)
        self.assertEqual(data["summary"]["max_magnitude"], 4.2)
        self.assertEqual(data["summary"]["avg_depth_km"], 8.0)
        self.assertEqual(data["timeline"][0]["date"], "2026-12-16")
        self.assertEqual(data["timeline"][0]["event_count"], 2)
        self.assertEqual(
            data["magnitude_distribution"],
            [{"magnitude_band": "3–3.9", "event_count": 1},
             {"magnitude_band": "4–4.9", "event_count": 1}],
        )
        self.assertIn("risk tahmini değildir", response.json()["notice"])

    def test_province_detail_rejects_invalid_date_range(self):
        response = self.client.get(
            "/analytics/earthquakes/province/Sivas?observed_from=2026-12-18T00:00:00Z&observed_to=2026-12-17T00:00:00Z"
        )
        self.assertEqual(response.status_code, 422)

    def test_ingestion_run_history_supports_stable_pagination(self):
        from datetime import datetime, timezone

        for run_id in ("run-a", "run-b", "run-c"):
            _ingestion_runs.append({
                "run_id": run_id,
                "source_id": "afad-earthquake",
                "operation": "latest_earthquakes_sync",
                "status": "succeeded",
                "started_at": datetime(2026, 12, 18, tzinfo=timezone.utc),
                "completed_at": datetime(2026, 12, 18, 0, 1, tzinfo=timezone.utc),
                "records_fetched": 1,
                "records_inserted": 1,
                "error_code": None,
                "error_message": None,
                "duration_ms": 100,
                "request_id": None,
                "parameters": {},
            })

        first = self.client.get(
            "/sources/ingestion-runs?source_id=afad-earthquake&limit=2&offset=0"
        )
        second = self.client.get(
            "/sources/ingestion-runs?source_id=afad-earthquake&limit=2&offset=2"
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        first_body, second_body = first.json(), second.json()
        self.assertEqual(first_body["total"], 3)
        self.assertEqual(first_body["count"], 2)
        self.assertTrue(first_body["has_more"])
        self.assertEqual(first_body["next_offset"], 2)
        self.assertEqual(second_body["count"], 1)
        self.assertFalse(second_body["has_more"])
        self.assertIsNone(second_body["next_offset"])
        self.assertEqual(
            [item["run_id"] for item in first_body["data"] + second_body["data"]],
            ["run-c", "run-b", "run-a"],
        )

    def test_afad_sync_rejects_missing_or_invalid_token(self):
        self.assertEqual(self.client.post("/sources/afad/earthquakes/sync").status_code, 401)
        wrong = self.client.post(
            "/sources/afad/earthquakes/sync",
            headers={"X-ANKA-Ingestion-Token": "wrong"},
        )
        self.assertEqual(wrong.status_code, 401)

    @patch.dict(os.environ, {}, clear=True)
    def test_afad_sync_fails_closed_when_token_is_not_configured(self):
        os.environ.pop("ANKA_INGESTION_TOKEN", None)
        response = self.client.post(
            "/sources/afad/earthquakes/sync",
            headers={"X-ANKA-Ingestion-Token": "test-ingestion-token"},
        )
        self.assertEqual(response.status_code, 503)

    @patch("anka_api.app.AfadEarthquakeClient.fetch_latest", new_callable=AsyncMock)
    def test_afad_sync_ingests_source_attributed_events(self, fetch_latest):
        fetch_latest.return_value = [{
            "record_id": "afad-test-1", "observed_at": "2026-12-17T19:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 2.8, "depth_km": 7.4, "province": "Sivas"},
            "unit": None, "longitude": 37.02, "latitude": 39.75, "quality": "unverified",
        }]
        response = self.client.post("/sources/afad/earthquakes/sync?limit=10", headers={"X-ANKA-Ingestion-Token": "test-ingestion-token"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["source"], "afad-earthquake")
        self.assertIsNone(body["data"])
        stored = next(item for item in _observations if item["source_record_id"] == "afad-test-1")
        self.assertEqual(stored["quality"], "unverified")
        self.assertEqual(stored["geometry"]["coordinates"], [37.02, 39.75])
        self.assertTrue(body["ingestion_run_id"])
        history = self.client.get("/sources/ingestion-runs?source_id=afad-earthquake")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["count"], 1)
        run = history.json()["data"][0]
        self.assertEqual(run["run_id"], body["ingestion_run_id"])
        self.assertEqual(run["status"], "succeeded")
        self.assertEqual(run["records_fetched"], 1)
        self.assertEqual(run["records_inserted"], 1)
        self.assertIsNotNone(run["completed_at"])

    @patch("anka_api.app.AfadEarthquakeClient.fetch_latest", new_callable=AsyncMock)
    def test_afad_sync_logs_persistence_traceback_without_exposing_it(self, fetch_latest):
        fetch_latest.return_value = [{
            "record_id": "afad-db-failure-1", "observed_at": "2026-12-17T19:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 2.8, "depth_km": 7.4, "province": "Sivas"},
            "unit": None, "longitude": 37.02, "latitude": 39.75, "quality": "unverified",
        }]
        repository = MagicMock()
        repository.register_source = AsyncMock()
        repository.create_ingestion_run = AsyncMock()
        repository.finish_ingestion_run = AsyncMock()
        repository.insert_observation = AsyncMock(side_effect=RuntimeError("simulated database write failure"))
        previous_repository = getattr(app.state, "repository", None)
        app.state.repository = repository
        try:
            with self.assertLogs("anka_api.app", level="ERROR") as captured:
                response = self.client.post("/sources/afad/earthquakes/sync?limit=1", headers={"X-ANKA-Ingestion-Token": "test-ingestion-token"})
        finally:
            app.state.repository = previous_repository

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["message"], "AFAD kayıtları ANKA'ya yazılamadı")
        self.assertIn("simulated database write failure", "\\n".join(captured.output))
        self.assertNotIn("simulated database write failure", response.text)
        repository.finish_ingestion_run.assert_awaited_once()
        finished = repository.finish_ingestion_run.await_args.args[1]
        self.assertEqual(finished["error_code"], "persistence_failed")
        self.assertEqual(finished["records_fetched"], 1)
        self.assertEqual(finished["records_inserted"], 0)

    @patch("anka_api.app.AfadEarthquakeClient.fetch_latest", new_callable=AsyncMock)
    def test_afad_sync_failure_is_recorded_without_leaking_exception(self, fetch_latest):
        fetch_latest.side_effect = AfadSourceError("token=super-secret")
        response = self.client.post("/sources/afad/earthquakes/sync", headers={"X-ANKA-Ingestion-Token": "test-ingestion-token"})
        self.assertEqual(response.status_code, 502)
        history = self.client.get("/sources/ingestion-runs?source_id=afad-earthquake")
        run = history.json()["data"][0]
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["error_code"], "source_fetch_failed")
        self.assertNotIn("super-secret", run["error_message"])
        self.assertEqual(run["records_fetched"], 0)


    def test_fusion_endpoint_links_nearby_cross_source_observations(self):
        first_source = self.source()
        first_source["source_id"] = "afad-earthquake"
        second_source = self.source()
        second_source["source_id"] = "nasa-modis-mod35-l2"
        first = self.client.post("/observations", json={
            "source": first_source, "record_id": "afad-fusion-1",
            "observed_at": "2026-12-18T09:50:30Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 3.2, "province": "Sivas"},
            "longitude": 37.0, "latitude": 39.0,
        })
        second = self.client.post("/observations", json={
            "source": second_source, "record_id": "modis-fusion-1",
            "observed_at": "2026-12-18T09:50:00Z",
            "measurement_type": "satellite.cloud_mask.byte0",
            "value": {"cloud_mask_byte0": 7},
            "longitude": 37.01, "latitude": 39.0,
        })
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)

        response = self.client.get(
            "/observations/fusion?max_distance_km=25&max_time_delta_seconds=3600"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 2)
        self.assertEqual(body["link_count"], 1)
        self.assertEqual(
            {item["measurement_type"] for item in body["observations"]},
            {"earthquake", "satellite.cloud_mask.byte0"},
        )
        self.assertEqual(body["observations"][1]["value"]["cloud_mask_byte0"], 7)
        self.assertIn("nedensellik", body["notice"])

    def test_fusion_endpoint_respects_time_and_distance_thresholds(self):
        for source_id, record_id, longitude, observed_at in (
            ("afad-earthquake", "fusion-a", 37.0, "2026-12-18T09:50:00Z"),
            ("nasa-modis-mod35-l2", "fusion-b", 37.01, "2026-12-18T09:51:00Z"),
        ):
            source = self.source()
            source["source_id"] = source_id
            response = self.client.post("/observations", json={
                "source": source, "record_id": record_id,
                "observed_at": observed_at,
                "measurement_type": "test.measurement",
                "value": {"raw": record_id},
                "longitude": longitude, "latitude": 39.0,
            })
            self.assertEqual(response.status_code, 201)
        too_small = self.client.get("/observations/fusion?max_distance_km=0.1")
        self.assertEqual(too_small.status_code, 200)
        self.assertEqual(too_small.json()["link_count"], 0)
        too_short = self.client.get(
            "/observations/fusion?max_time_delta_seconds=0.5"
        )
        self.assertEqual(too_short.status_code, 200)
        self.assertEqual(too_short.json()["link_count"], 0)

    def test_fusion_endpoint_rejects_invalid_thresholds_and_date_range(self):
        self.assertEqual(
            self.client.get("/observations/fusion?max_distance_km=0").status_code,
            422,
        )
        self.assertEqual(
            self.client.get(
                "/observations/fusion?observed_from=2026-12-18T00:00:00Z"
                "&observed_to=2026-12-17T00:00:00Z"
            ).status_code,
            422,
        )

    def test_source_status_reports_stored_coverage_not_live_connectivity(self):
        response = self.client.post("/observations", json={
            "source": {**self.source(), "source_id": "afad-earthquake"},
            "record_id": "afad-status-1", "observed_at": "2026-12-18T08:00:00Z",
            "measurement_type": "earthquake", "value": {"magnitude": 2.9, "province": "Sivas"},
            "longitude": 37.0, "latitude": 39.0,
        })
        self.assertEqual(response.status_code, 201)
        status = self.client.get("/sources/status")
        self.assertEqual(status.status_code, 200)
        body = status.json()
        afad = next(x for x in body["data"] if x["source_id"] == "afad-earthquake")
        modis = next(x for x in body["data"] if x["source_id"] == "nasa-modis-mod35-l2")
        self.assertEqual(afad["stored_record_count"], 1)
        self.assertEqual(afad["status"], "has_stored_data")
        self.assertEqual(modis["status"], "no_stored_data")
        self.assertEqual(body["status_scope"], "local_storage_only")
        self.assertIn("anlık bağlantı testi yapmaz", body["notice"])


    def test_observation_quality_endpoint_reports_partial_records(self):
        from datetime import datetime, timezone
        observed_at = datetime.now(timezone.utc).isoformat()
        response = self.client.post("/observations", json={
            "source": self.source(),
            "record_id": "quality-partial-1",
            "observed_at": observed_at,
            "measurement_type": "air.pm25",
            "value": 12,
            "quality": "unverified",
        })
        self.assertEqual(response.status_code, 201)
        quality = self.client.get("/observations/quality?source_id=test-source")
        self.assertEqual(quality.status_code, 200, quality.text)
        body = quality.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["assessment_counts"]["partial"], 1)
        report = body["reports"][0]
        self.assertEqual(report["source_quality"], "unverified")
        self.assertEqual(report["observation"]["source_record_id"], "quality-partial-1")
        self.assertEqual(report["observation"]["source_id"], "test-source")
        self.assertIsNone(report["observation"]["longitude"])
        self.assertIsNone(report["observation"]["latitude"])
        codes = {finding["code"] for finding in report["findings"]}
        self.assertIn("missing_coordinates", codes)
        self.assertIn("source_quality_not_verified", codes)
        self.assertIn("bilimsel doğrulama", body["notice"])

    def test_observation_quality_endpoint_paginates_without_overlapping_records(self):
        from datetime import datetime, timezone
        for index in range(3):
            response = self.client.post("/observations", json={
                "source": self.source(),
                "record_id": f"quality-page-{index}",
                "observed_at": "2026-12-18T12:00:00+00:00",
                "measurement_type": "air.pm25",
                "value": 12,
                "quality": "verified",
                "longitude": 37.0,
                "latitude": 39.0,
            })
            self.assertEqual(response.status_code, 201)
        first = self.client.get("/observations/quality?source_id=test-source&limit=2&offset=0")
        second = self.client.get("/observations/quality?source_id=test-source&limit=2&offset=2")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        first_body, second_body = first.json(), second.json()
        repeated_first = self.client.get("/observations/quality?source_id=test-source&limit=2&offset=0")
        self.assertEqual(repeated_first.status_code, 200, repeated_first.text)
        self.assertEqual(
            [row["observation"]["source_record_id"] for row in first_body["reports"]],
            [row["observation"]["source_record_id"] for row in repeated_first.json()["reports"]],
        )
        self.assertEqual(first_body["pagination"], {
            "offset": 0, "limit": 2, "returned": 2, "has_more": True, "next_offset": 2,
        })
        self.assertEqual(second_body["pagination"]["returned"], 1)
        self.assertFalse(second_body["pagination"]["has_more"])
        first_ids = {row["observation"]["source_record_id"] for row in first_body["reports"]}
        second_ids = {row["observation"]["source_record_id"] for row in second_body["reports"]}
        self.assertEqual(len(first_ids & second_ids), 0)
        self.assertEqual(len(first_ids | second_ids), 3)

    def test_observation_quality_endpoint_filters_and_validates_parameters(self):
        from datetime import datetime, timezone
        self.client.post("/observations", json={
            "source": self.source(),
            "record_id": "quality-filter-1",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "measurement_type": "air.pm25",
            "value": 12,
            "quality": "verified",
            "longitude": 37.0,
            "latitude": 39.0,
        })
        filtered = self.client.get(
            "/observations/quality?measurement_type=air.pm25&max_age_seconds=3600"
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["total"], 1)
        self.assertEqual(filtered.json()["assessment_counts"]["complete"], 1)
        self.assertEqual(filtered.json()["reports"][0]["observation"]["longitude"], 37.0)
        self.assertEqual(filtered.json()["reports"][0]["observation"]["latitude"], 39.0)
        self.assertEqual(
            self.client.get("/observations/quality?max_age_seconds=-1").status_code,
            422,
        )
        self.assertEqual(
            self.client.get(
                "/observations/quality?observed_from=2026-12-18T00:00:00Z"
                "&observed_to=2026-12-17T00:00:00Z"
            ).status_code,
            422,
        )


if __name__ == "__main__":
    unittest.main()
