import unittest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from anka_api.app import app, _observations, _lock


class ApiApplicationTests(unittest.TestCase):
    def setUp(self):
        with _lock:
            _observations.clear()
        self.client = TestClient(app)

    def source(self):
        return {
            "source_id": "test-source",
            "display_name": "Test Source",
            "license_ref": "test-license",
            "attribution": "Test attribution",
        }

    def test_health_and_request_id(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")
        self.assertTrue(response.headers.get("X-Request-ID"))

    def test_create_and_filter_observation(self):
        response = self.client.post("/observations", json={
            "source": self.source(),
            "record_id": "r-1",
            "observed_at": "2026-12-17T10:00:00+03:00",
            "measurement_type": "earthquake_magnitude",
            "value": 4.2,
            "quality": "unverified",
            "longitude": 36.0,
            "latitude": 39.0,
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
            "source": self.source(),
            "observed_at": "2026-12-17T10:00:00",
            "measurement_type": "temperature",
            "value": 12,
        })
        self.assertEqual(response.status_code, 422)

    def test_extra_fields_rejected(self):
        payload = {
            "source": self.source(),
            "observed_at": "2026-12-17T10:00:00Z",
            "measurement_type": "temperature",
            "value": 12,
            "unexpected": True,
        }
        self.assertEqual(self.client.post("/observations", json=payload).status_code, 422)

    def test_limit_is_bounded(self):
        self.assertEqual(self.client.get("/observations?limit=900").status_code, 422)

    @patch("anka_api.app.AfadEarthquakeClient.fetch_latest", new_callable=AsyncMock)
    def test_afad_sync_ingests_source_attributed_events(self, fetch_latest):
        fetch_latest.return_value = [{
            "record_id": "afad-test-1",
            "observed_at": "2026-12-17T19:00:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 2.8, "depth_km": 7.4, "province": "Sivas"},
            "unit": None,
            "longitude": 37.02,
            "latitude": 39.75,
            "quality": "unverified",
        }]
        response = self.client.post("/sources/afad/earthquakes/sync?limit=10")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["source"], "afad-earthquake")
        self.assertEqual(body["data"][0]["quality"], "unverified")
        self.assertEqual(body["data"][0]["geometry"]["coordinates"], [37.02, 39.75])


if __name__ == "__main__":
    unittest.main()
