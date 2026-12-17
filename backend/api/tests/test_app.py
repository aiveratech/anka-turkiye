import unittest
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


if __name__ == "__main__":
    unittest.main()
