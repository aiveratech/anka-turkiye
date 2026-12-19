import unittest
from datetime import datetime, timezone

from anka_api.database import ObservationRepository


class _Connection:
    def __init__(self):
        self.fetchrow_args = None

    async def fetchrow(self, query, *args):
        self.fetchrow_args = args
        return {"observation_id": 1}


class _Acquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class _Pool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return _Acquire(self.connection)


class ObservationTimestampBindingTests(unittest.IsolatedAsyncioTestCase):
    async def test_insert_observation_converts_iso_strings_to_aware_datetimes(self):
        connection = _Connection()
        repository = ObservationRepository(_Pool(connection))
        await repository.insert_observation({
            "source_id": "afad-earthquake",
            "source_record_id": "afad-123",
            "observed_at": "2026-12-19T21:28:06Z",
            "ingested_at": "2026-12-19T21:30:00Z",
            "measurement_type": "earthquake",
            "value": {"magnitude": 3.2},
            "unit": None,
            "geometry": {"type": "Point", "coordinates": [37.0, 39.0]},
            "quality": "unverified",
            "license_ref": "AFAD",
        })

        observed_at, ingested_at = connection.fetchrow_args[2:4]
        self.assertIsInstance(observed_at, datetime)
        self.assertIsInstance(ingested_at, datetime)
        self.assertEqual(observed_at, datetime(2026, 12, 19, 21, 28, 6, tzinfo=timezone.utc))
        self.assertEqual(ingested_at.tzinfo, timezone.utc)


if __name__ == "__main__":
    unittest.main()
