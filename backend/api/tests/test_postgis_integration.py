"""Real PostgreSQL/PostGIS repository integration tests.

Run with DATABASE_URL set after applying migrations 001 and 002.
"""

from __future__ import annotations

import json
import os
import unittest
from datetime import datetime, timezone

import asyncpg

from anka_api.database import ObservationRepository


@unittest.skipUnless(os.getenv("DATABASE_URL"), "DATABASE_URL is required for PostGIS integration tests")
class PostGisRepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.pool = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=1, max_size=3)
        self.repository = ObservationRepository(self.pool)
        self.source_id = "anka-postgis-integration-test"
        await self.repository.register_source({
            "source_id": self.source_id,
            "display_name": "ANKA PostGIS Integration Test",
            "license_ref": "test-only",
            "attribution": "ANKA CI",
        })

    async def asyncTearDown(self):
        async with self.pool.acquire() as connection:
            await connection.execute(
                "DELETE FROM observations WHERE source_id = ANY($1::text[])",
                [self.source_id, getattr(self, "noise_source_id", self.source_id)],
            )
            await connection.execute("DELETE FROM source_granules WHERE source_id = $1", self.source_id)
            await connection.execute(
                "DELETE FROM data_sources WHERE source_id = ANY($1::text[])",
                [self.source_id, getattr(self, "noise_source_id", self.source_id)],
            )
        await self.pool.close()

    async def _insert(
        self, record_id: str, observed_at: datetime, province: str,
        magnitude: float, depth: float, *, district: str | None = None,
    ):
        value = {"province": province, "magnitude": magnitude, "depth_km": depth}
        if district is not None:
            value["district"] = district
        return await self.repository.insert_observation({
            "source_id": self.source_id,
            "source_record_id": record_id,
            "observed_at": observed_at,
            "ingested_at": datetime.now(timezone.utc),
            "measurement_type": "earthquake",
            "value": value,
            "unit": None,
            "geometry": {"type": "Point", "coordinates": [37.0, 39.7]},
            "quality": "unverified",
            "license_ref": "test-only",
        })

    async def test_upsert_date_filter_and_province_analytics(self):
        first_time = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
        updated = await self._insert("event-1", first_time, "Sivas", 4.2, 8.0)
        same = await self._insert("event-1", first_time, "Sivas", 4.5, 10.0)
        self.assertEqual(updated["observation_id"], same["observation_id"])

        await self._insert(
            "event-2",
            datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc),
            "Sivas",
            3.1,
            6.0,
        )
        rows = await self.repository.list_observations(
            source_id=self.source_id,
            measurement_type="earthquake",
            observed_from=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc),
            observed_to=datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc),
            province="Sivas",
            min_magnitude=4.0,
            limit=20,
        )
        self.assertEqual(len(rows), 1)
        row_value = rows[0]["value"]
        if isinstance(row_value, str):
            row_value = json.loads(row_value)
        self.assertEqual(row_value["magnitude"], 4.5)

        summary = await self.repository.earthquake_province_summary(
            observed_from=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc),
            observed_to=datetime(2026, 12, 18, 23, 59, tzinfo=timezone.utc),
        )
        sivas = next(row for row in summary if row["province"] == "Sivas")
        self.assertEqual(sivas["event_count"], 2)
        self.assertEqual(sivas["max_magnitude"], 4.5)
        self.assertEqual(sivas["avg_depth_km"], 8.0)
        timeline = await self.repository.earthquake_daily_timeline(
            source_id=self.source_id,
            observed_from=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc),
            observed_to=datetime(2026, 12, 18, 23, 59, tzinfo=timezone.utc),
        )
        self.assertEqual([row["date"] for row in timeline], ["2026-12-17", "2026-12-18"])
        self.assertEqual([row["event_count"] for row in timeline], [1, 1])
        self.assertEqual(timeline[0]["max_magnitude"], 4.5)
        density = await self.repository.earthquake_spatial_density(
            source_id=self.source_id,
            observed_from=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc),
            observed_to=datetime(2026, 12, 18, 23, 59, tzinfo=timezone.utc),
            grid_size=10000,
            location_query="Sivas",
            min_magnitude=3.0,
            min_depth_km=9.0,
        )
        self.assertEqual(len(density), 1)
        self.assertEqual(density[0]["event_count"], 1)
        self.assertEqual(density[0]["max_magnitude"], 4.5)



    async def test_province_daily_comparison_applies_location_query_in_postgis(self):
        observed_at = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
        await self._insert(
            "trend-merkez", observed_at, "Sivas", 4.1, 8.0, district="Merkez"
        )
        await self._insert(
            "trend-gurun", observed_at, "Sivas", 3.2, 12.0, district="Gürün"
        )

        rows = await self.repository.earthquake_province_daily_comparison(
            ["Sivas"],
            observed_from=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc),
            observed_to=datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc),
            location_query="Merkez",
        )

        self.assertEqual(
            rows,
            [{"province": "Sivas", "date": "2026-12-17", "event_count": 1}],
        )


    async def test_province_daily_comparison_combines_location_magnitude_and_depth_filters(self):
        observed_at = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
        await self._insert(
            "trend-match", observed_at, "Sivas", 4.2, 8.0, district="Merkez"
        )
        await self._insert(
            "trend-low-mag", observed_at, "Sivas", 3.2, 8.0, district="Merkez"
        )
        await self._insert(
            "trend-deep", observed_at, "Sivas", 4.3, 18.0, district="Merkez"
        )
        await self._insert(
            "trend-other-district", observed_at, "Sivas", 4.2, 8.0, district="Gürün"
        )
        await self.repository.insert_observation({
            "source_id": self.source_id,
            "source_record_id": "trend-no-magnitude",
            "observed_at": observed_at,
            "ingested_at": datetime.now(timezone.utc),
            "measurement_type": "earthquake",
            "value": {"province": "Sivas", "district": "Merkez", "depth_km": 8.0},
            "unit": None,
            "geometry": {"type": "Point", "coordinates": [37.0, 39.7]},
            "quality": "unverified",
            "license_ref": "test-only",
        })

        rows = await self.repository.earthquake_province_daily_comparison(
            ["Sivas"],
            observed_from=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc),
            observed_to=datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc),
            min_magnitude=4.0,
            max_magnitude=4.5,
            min_depth_km=5.0,
            max_depth_km=10.0,
            location_query="Merkez",
        )

        self.assertEqual(
            rows,
            [{"province": "Sivas", "date": "2026-12-17", "event_count": 1}],
        )


    async def test_atomic_granule_ingestion_rejects_checksum_collision(self):
        granule = {
            "source_id": self.source_id,
            "granule_id": "MOD35_L2.A2026352.1010.061.atomic",
            "source_file": "MOD35_L2.A2026352.1010.061.atomic.hdf",
            "source_sha256": "a" * 64,
            "product": "MOD35_L2",
            "acquisition_at": datetime(2026, 12, 18, 10, 10, tzinfo=timezone.utc),
            "grid": "native-modis-5km-swath",
            "sampling": "center-1km-pixel-3x3-per-5km-cell",
            "quality_status": "unverified",
            "feature_count": 1,
            "conversion_metadata": {"reprojected": False},
        }
        source = {
            "source_id": self.source_id,
            "display_name": "ANKA PostGIS Integration Test",
            "license_ref": "test-only",
            "attribution": "ANKA CI",
        }
        observation = {
            "source_id": self.source_id,
            "source_record_id": granule["granule_id"] + ":0:0",
            "observed_at": granule["acquisition_at"],
            "ingested_at": datetime.now(timezone.utc),
            "measurement_type": "satellite.cloud_mask.byte0",
            "value": {"cloud_mask_byte0": 127},
            "unit": None,
            "geometry": {"type": "Point", "coordinates": [37.0, 39.7]},
            "quality": "unverified",
            "license_ref": "test-only",
        }
        self.assertEqual(
            await self.repository.ingest_source_granule(source, granule, [observation]), 1
        )
        with self.assertRaisesRegex(ValueError, "different source_sha256"):
            await self.repository.ingest_source_granule(
                source, {**granule, "source_sha256": "b" * 64},
                [{**observation, "source_record_id": granule["granule_id"] + ":1:0"}],
            )
        stored = await self.repository.get_source_granule(
            self.source_id, granule["granule_id"]
        )
        self.assertEqual(stored["source_sha256"], "a" * 64)
        rows = await self.repository.list_observations(
            source_id=self.source_id, measurement_type="satellite.cloud_mask.byte0"
        )
        self.assertEqual(len(rows), 1)

    async def test_source_granule_manifest_upsert_and_lookup(self):
        manifest = {
            "source_id": self.source_id,
            "granule_id": "MOD35_L2.A2026352.1010.061.test",
            "source_file": "MOD35_L2.A2026352.1010.061.test.hdf",
            "source_sha256": "a" * 64,
            "product": "MOD35_L2",
            "acquisition_at": datetime(2026, 12, 18, 10, 10, tzinfo=timezone.utc),
            "grid": "native-modis-5km-swath",
            "sampling": "center-1km-pixel-3x3-per-5km-cell",
            "quality_status": "raw-source-values-not-independent-validation",
            "feature_count": 12,
            "conversion_metadata": {"reprojected": False, "gibs_aligned": False},
        }
        first = await self.repository.upsert_source_granule(manifest)
        second = await self.repository.upsert_source_granule({**manifest, "feature_count": 13})
        self.assertEqual(first["granule_id"], second["granule_id"])
        self.assertEqual(second["feature_count"], 13)
        stored = await self.repository.get_source_granule(
            self.source_id, manifest["granule_id"]
        )
        self.assertIsNotNone(stored)
        self.assertEqual(stored["source_sha256"], "a" * 64)
        self.assertEqual(stored["conversion_metadata"]["reprojected"], False)


    async def test_large_archive_offset_pagination_uses_composite_index(self):
        """Exercise deep-page reads against 100k real PostGIS rows without timing gates."""
        base_time = datetime(2020, 1, 1, tzinfo=timezone.utc)
        self.noise_source_id = "anka-postgis-pagination-noise"
        await self.repository.register_source({
            "source_id": self.noise_source_id,
            "display_name": "ANKA PostGIS Pagination Noise",
            "license_ref": "test-only",
            "attribution": "ANKA CI",
        })
        async with self.pool.acquire() as connection:
            await connection.execute(
                """
                INSERT INTO observations (
                    source_id, source_record_id, observed_at,
                    measurement_type, value, quality, license_ref
                )
                SELECT $1, 'perf-' || n::text,
                    $2::timestamptz + n * interval '1 second',
                    'earthquake',
                    jsonb_build_object(
                        'province', 'Sivas',
                        'magnitude', 3.0 + (n % 40)::double precision / 10.0
                    ),
                    'unverified', 'test-only'
                FROM generate_series(1, 100000) AS n
                """,
                self.source_id, base_time,
            )
            # Add unrelated observations from the same source. They make the
            # source/type predicate selective enough to demonstrate why the
            # composite index matters for deep pages.
            await connection.execute(
                """
                INSERT INTO observations (
                    source_id, source_record_id, observed_at,
                    measurement_type, value, quality, license_ref
                )
                SELECT $1, 'noise-' || n::text,
                    $2::timestamptz + interval '2 years' + n * interval '1 second',
                    'weather',
                    jsonb_build_object('province', 'Sivas'),
                    'unverified', 'test-only'
                FROM generate_series(1, 100000) AS n
                """,
                self.noise_source_id, base_time,
            )
            await connection.execute("ANALYZE observations")

        first_page = await self.repository.list_observations(
            source_id=self.source_id, measurement_type="earthquake",
            limit=100, offset=50000,
        )
        second_page = await self.repository.list_observations(
            source_id=self.source_id, measurement_type="earthquake",
            limit=100, offset=50100,
        )

        self.assertEqual(len(first_page), 100)
        self.assertEqual(len(second_page), 100)
        first_ids = {row["observation_id"] for row in first_page}
        second_ids = {row["observation_id"] for row in second_page}
        self.assertFalse(first_ids.intersection(second_ids))
        self.assertGreater(first_page[0]["observed_at"], first_page[-1]["observed_at"])
        self.assertGreater(first_page[-1]["observed_at"], second_page[0]["observed_at"])

        async with self.pool.acquire() as connection:
            plan_payload = await connection.fetchval(
                """
                EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                SELECT observation_id
                FROM observations
                WHERE source_id = 'anka-postgis-integration-test'
                  AND measurement_type = 'earthquake'
                ORDER BY observed_at DESC, observation_id DESC
                LIMIT 100 OFFSET 50000
                """
            )
        plan = json.loads(plan_payload) if isinstance(plan_payload, str) else plan_payload
        nodes = []

        def collect_nodes(node):
            nodes.append(node)
            for child in node.get("Plans", []):
                collect_nodes(child)

        collect_nodes(plan[0]["Plan"])
        index_names = {node.get("Index Name") for node in nodes}
        self.assertIn("observations_source_type_time_id_idx", index_names)
        self.assertEqual(plan[0]["Plan"]["Actual Rows"], 100)


if __name__ == "__main__":
    unittest.main()
