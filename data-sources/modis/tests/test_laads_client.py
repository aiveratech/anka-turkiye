import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from laads_client import LaadsError, discover_granules, download_granule


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class LaadsClientTests(unittest.TestCase):
    def granule(self, name="MOD35_L2.A2026352.0830.061.2026352180000.hdf"):
        return {
            "name": name,
            "downloadsLink": (
                "https://ladsweb.modaps.eosdis.nasa.gov/api/v2/content/archives/"
                + name
            ),
            "size": 4,
            "md5sum": hashlib.md5(b"data").hexdigest(),
            "start": "2026-12-18 08:30:00",
            "status": "Online",
        }

    def test_discovery_uses_product_collection_and_bounded_region(self):
        payload = {"content": [self.granule()], "nextPageLink": None}
        with patch("laads_client._request", return_value=FakeResponse(json.dumps(payload).encode())) as request:
            found = discover_granules("2026-12-18", "2026-12-18", max_results=3)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["product"], "MOD35_L2")
        self.assertIn("collections=61", request.call_args.args[0])

    def test_discovery_follows_valid_pagination_and_deduplicates(self):
        first = {
            "content": [self.granule()],
            "nextPageLink": "https://ladsweb.modaps.eosdis.nasa.gov/api/v2/content/details?page=2",
        }
        second = {"content": [self.granule()], "nextPageLink": None}
        with patch(
            "laads_client._request",
            side_effect=[
                FakeResponse(json.dumps(first).encode()),
                FakeResponse(json.dumps(second).encode()),
            ],
        ) as request:
            found = discover_granules("2026-12-18", "2026-12-18", max_results=3)
        self.assertEqual(len(found), 1)
        self.assertEqual(request.call_count, 2)

    def test_discovery_rejects_untrusted_pagination_host(self):
        payload = {
            "content": [],
            "nextPageLink": "https://ladsweb.modaps.eosdis.nasa.gov.attacker.invalid/api/v2/content/details?page=2",
        }
        with patch("laads_client._request", return_value=FakeResponse(json.dumps(payload).encode())):
            with self.assertRaises(LaadsError):
                discover_granules("2026-12-18", "2026-12-18", max_results=3)

    def test_discovery_rejects_invalid_range(self):
        with self.assertRaises(LaadsError):
            discover_granules("2026-12-19", "2026-12-18")

    def test_download_checks_size_and_md5(self):
        data = b"data"
        granule = {
            "name": "MOD35_L2.A2026352.0830.061.2026352180000.hdf",
            "url": "https://ladsweb.modaps.eosdis.nasa.gov/api/v2/content/archives/file",
            "size": len(data), "md5": hashlib.md5(data).hexdigest()
        }
        with tempfile.TemporaryDirectory() as folder, patch(
            "laads_client._request", return_value=FakeResponse(data)
        ):
            path = download_granule(granule, folder, token="test-token")
            self.assertEqual(Path(path).read_bytes(), data)

    def test_download_rejects_untrusted_host(self):
        granule = {
            "name": "MOD35_L2.A2026352.0830.061.2026352180000.hdf",
            "url": "https://ladsweb.modaps.eosdis.nasa.gov.attacker.invalid/api/v2/content/archives/file",
            "size": 4,
        }
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(LaadsError):
                download_granule(granule, folder, token="test-token")

    def test_download_rejects_checksum_mismatch(self):
        granule = {
            "name": "MOD35_L2.A2026352.0830.061.2026352180000.hdf",
            "url": "https://ladsweb.modaps.eosdis.nasa.gov/api/v2/content/archives/file",
            "size": 4, "md5": "00000000000000000000000000000000"
        }
        with tempfile.TemporaryDirectory() as folder, patch(
            "laads_client._request", return_value=FakeResponse(b"data")
        ):
            with self.assertRaises(LaadsError):
                download_granule(granule, folder, token="test-token", retries=0)


if __name__ == "__main__":
    unittest.main()
