import unittest
from datetime import timezone

import httpx

from afad_source import (
    AFAD_ENDPOINT,
    AfadEarthquakeClient,
    AfadSourceError,
    normalize_afad_event,
)


SAMPLE = {
    "eventID": "afad-123",
    "location": "Sivas merkez",
    "latitude": "39.75",
    "longitude": "37.02",
    "depth": "7.4",
    "type": "ML",
    "magnitude": "2.8",
    "country": "Türkiye",
    "province": "Sivas",
    "district": "Merkez",
    "date": "2026-12-17T19:00:00",
    "isEventUpdate": False,
    "rms": "0.62",
}


class AfadNormalizationTests(unittest.TestCase):
    def test_normalizes_afad_record(self):
        record = normalize_afad_event(SAMPLE)
        self.assertEqual(record["record_id"], "afad-123")
        self.assertEqual(record["measurement_type"], "earthquake")
        self.assertEqual(record["quality"], "unverified")
        self.assertEqual(record["longitude"], 37.02)
        self.assertEqual(record["latitude"], 39.75)
        self.assertEqual(record["value"]["province"], "Sivas")
        self.assertEqual(record["observed_at"], "2026-12-17T19:00:00Z")

    def test_rejects_missing_event_id(self):
        with self.assertRaises(AfadSourceError):
            normalize_afad_event({**SAMPLE, "eventID": ""})

    def test_rejects_invalid_coordinates(self):
        with self.assertRaises(AfadSourceError):
            normalize_afad_event({**SAMPLE, "latitude": "91"})


class AfadClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetches_and_normalizes_json(self):
        async def handler(request):
            self.assertEqual(request.url.host, "servisnet.afad.gov.tr")
            self.assertEqual(request.url.params["limit"], "25")
            return httpx.Response(200, json=[SAMPLE])

        transport = httpx.MockTransport(handler)
        client = AfadEarthquakeClient(transport=transport)
        records = await client.fetch_latest(limit=25)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["record_id"], "afad-123")

    async def test_rejects_non_array_response(self):
        async def handler(request):
            return httpx.Response(200, json={"error": "bad response"})

        client = AfadEarthquakeClient(transport=httpx.MockTransport(handler))
        with self.assertRaises(AfadSourceError):
            await client.fetch_latest()

    async def test_limit_validation(self):
        client = AfadEarthquakeClient()
        with self.assertRaises(ValueError):
            await client.fetch_latest(limit=1001)


if __name__ == "__main__":
    unittest.main()
