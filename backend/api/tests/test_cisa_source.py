import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from anka_api.app import app
from anka_api.cisa_source import clear_kev_cache


class CisaKevEndpointTests(unittest.TestCase):
    def setUp(self):
        clear_kev_cache()
        self.client = TestClient(app)

    def tearDown(self):
        clear_kev_cache()

    def catalog(self):
        return {
            "catalogVersion": "2026.12.20",
            "dateReleased": "2026-12-20T00:00:00Z",
            "count": 2,
            "fetched_at": "2026-12-20T00:01:00Z",
            "vulnerabilities": [
                {
                    "cveID": "CVE-2026-11111",
                    "vendorProject": "Example Vendor",
                    "product": "Example Product",
                    "vulnerabilityName": "Remote code execution",
                    "shortDescription": "Example vulnerability.",
                    "dateAdded": "2026-12-19",
                    "requiredAction": "Apply vendor mitigations.",
                    "dueDate": "2027-01-01",
                },
                {
                    "cveID": "CVE-2026-22222",
                    "vendorProject": "Another Vendor",
                    "product": "Other Product",
                    "vulnerabilityName": "Information disclosure",
                    "shortDescription": "Another example.",
                    "dateAdded": "2026-12-18",
                    "requiredAction": "Apply vendor updates.",
                    "dueDate": "2027-01-02",
                },
            ],
        }

    @patch("anka_api.app.get_kev_catalog", new_callable=AsyncMock)
    def test_returns_public_cisa_catalog_and_source_metadata(self, get_catalog):
        get_catalog.return_value = self.catalog()
        response = self.client.get("/sources/cisa/known-exploited-vulnerabilities")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["data"][0]["cveID"], "CVE-2026-11111")
        self.assertEqual(body["source"]["id"], "cisa-kev")
        self.assertEqual(body["source"]["catalog_version"], "2026.12.20")
        self.assertIn("tek başına", body["notice"])

    @patch("anka_api.app.get_kev_catalog", new_callable=AsyncMock)
    def test_search_and_limit_filter_public_entries(self, get_catalog):
        get_catalog.return_value = self.catalog()
        response = self.client.get(
            "/sources/cisa/known-exploited-vulnerabilities?q=another&limit=1"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["data"][0]["cveID"], "CVE-2026-22222")

    @patch("anka_api.app.get_kev_catalog", new_callable=AsyncMock)
    def test_upstream_failure_returns_gateway_error(self, get_catalog):
        from anka_api.cisa_source import CisaKevSourceError
        get_catalog.side_effect = CisaKevSourceError("upstream unavailable")
        response = self.client.get("/sources/cisa/known-exploited-vulnerabilities")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["error"]["code"], "http_error")

    def test_limit_is_bounded(self):
        response = self.client.get(
            "/sources/cisa/known-exploited-vulnerabilities?limit=101"
        )
        self.assertEqual(response.status_code, 422)
