"""Async PostgreSQL persistence adapter for ANKA observations."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import asyncpg


class ObservationRepository:
    """Persistence adapter. Expects database migrations 001 and 002 to be applied."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def register_source(self, source: dict[str, Any]) -> None:
        async with self._pool.acquire() as connection:
            await connection.execute(
                """
                INSERT INTO data_sources
                    (source_id, display_name, license_ref, attribution, terms_url)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (source_id) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    license_ref = EXCLUDED.license_ref,
                    attribution = EXCLUDED.attribution,
                    terms_url = EXCLUDED.terms_url,
                    updated_at = now()
                """,
                source["source_id"], source["display_name"], source["license_ref"],
                source["attribution"], source.get("terms_url"),
            )

    async def insert_observation(self, observation: dict[str, Any]) -> dict[str, Any]:
        geometry = observation.get("geometry")
        longitude, latitude = geometry["coordinates"] if geometry else (None, None)
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                INSERT INTO observations (
                    source_id, source_record_id, observed_at, ingested_at,
                    measurement_type, value, unit, location, quality, license_ref
                )
                VALUES (
                    $1, $2, $3, $4, $5, $6::jsonb, $7,
                    CASE WHEN $8::double precision IS NULL THEN NULL
                         ELSE ST_SetSRID(ST_MakePoint($8, $9), 4326)::geography END,
                    $10, $11
                )
                ON CONFLICT (source_id, source_record_id)
                    WHERE source_record_id IS NOT NULL
                DO UPDATE SET
                    observed_at = EXCLUDED.observed_at,
                    ingested_at = EXCLUDED.ingested_at,
                    measurement_type = EXCLUDED.measurement_type,
                    value = EXCLUDED.value,
                    unit = EXCLUDED.unit,
                    location = EXCLUDED.location,
                    quality = EXCLUDED.quality,
                    license_ref = EXCLUDED.license_ref
                RETURNING observation_id, source_id, source_record_id,
                    observed_at, ingested_at, measurement_type, value, unit,
                    ST_X(location::geometry) AS longitude,
                    ST_Y(location::geometry) AS latitude, quality, license_ref
                """,
                observation["source_id"], observation.get("source_record_id"),
                observation["observed_at"], observation["ingested_at"],
                observation["measurement_type"], json.dumps(observation["value"]),
                observation.get("unit"), longitude, latitude,
                observation["quality"], observation["license_ref"],
            )
        return dict(row)

    async def list_observations(
        self,
        *,
        source_id: str | None = None,
        measurement_type: str | None = None,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        province: str | None = None,
        min_magnitude: float | None = None,
        max_magnitude: float | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT observation_id, source_id, source_record_id,
                    observed_at, ingested_at, measurement_type, value, unit,
                    ST_X(location::geometry) AS longitude,
                    ST_Y(location::geometry) AS latitude, quality, license_ref
                FROM observations
                WHERE ($1::text IS NULL OR source_id = $1)
                  AND ($2::text IS NULL OR measurement_type = $2)
                  AND ($3::timestamptz IS NULL OR observed_at >= $3)
                  AND ($4::timestamptz IS NULL OR observed_at <= $4)
                  AND ($5::text IS NULL OR lower(value ->> 'province') = lower($5))
                  AND (
                    $6::double precision IS NULL
                    OR CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision >= $6
                        ELSE false
                    END
                  )
                  AND (
                    $7::double precision IS NULL
                    OR CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision <= $7
                        ELSE false
                    END
                  )
                ORDER BY observed_at DESC, observation_id DESC
                LIMIT $8
                """,
                source_id, measurement_type, observed_from, observed_to, province,
                min_magnitude, max_magnitude, limit,
            )
        return [dict(row) for row in rows]

    async def earthquake_archive_coverage(self, source_id: str = "afad-earthquake") -> dict[str, Any]:
        """Return the observed coverage of earthquake records currently stored."""
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                SELECT count(*)::bigint AS record_count,
                    min(observed_at) AS oldest_observed_at,
                    max(observed_at) AS newest_observed_at,
                    count(DISTINCT nullif(trim(value ->> 'province'), ''))::bigint AS province_count
                FROM observations
                WHERE source_id = $1 AND measurement_type = 'earthquake'
                """,
                source_id,
            )
        return dict(row)


    async def earthquake_province_summary(
        self,
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
    ) -> list[dict[str, Any]]:
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    value ->> 'province' AS province,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km,
                    max(observed_at) AS latest_observed_at
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND ($1::timestamptz IS NULL OR observed_at >= $1)
                  AND ($2::timestamptz IS NULL OR observed_at <= $2)
                  AND nullif(trim(value ->> 'province'), '') IS NOT NULL
                GROUP BY value ->> 'province'
                ORDER BY event_count DESC, province ASC
                """,
                observed_from, observed_to,
            )
        return [dict(row) for row in rows]


    async def earthquake_province_detail(
        self,
        province: str,
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
    ) -> dict[str, Any]:
        """Return stored earthquake summary, UTC daily counts and magnitude bands."""
        async with self._pool.acquire() as connection:
            summary = await connection.fetchrow(
                """
                SELECT count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km,
                    max(observed_at) AS latest_observed_at
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND lower(trim(value ->> 'province')) = lower(trim($1))
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                """,
                province, observed_from, observed_to,
            )
            timeline = await connection.fetch(
                """
                SELECT (observed_at AT TIME ZONE 'UTC')::date::text AS date,
                       count(*)::bigint AS event_count,
                       max(CASE
                           WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                           THEN (value ->> 'magnitude')::double precision
                       END) AS max_magnitude
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND lower(trim(value ->> 'province')) = lower(trim($1))
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                GROUP BY (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC
                """,
                province, observed_from, observed_to,
            )
            magnitude_distribution = await connection.fetch(
                """
                SELECT CASE
                    WHEN magnitude < 2 THEN '<2'
                    WHEN magnitude < 3 THEN '2–2.9'
                    WHEN magnitude < 4 THEN '3–3.9'
                    WHEN magnitude < 5 THEN '4–4.9'
                    WHEN magnitude < 6 THEN '5–5.9'
                    ELSE '6+'
                END AS magnitude_band,
                count(*)::bigint AS event_count
                FROM (
                    SELECT (value ->> 'magnitude')::double precision AS magnitude
                    FROM observations
                    WHERE measurement_type = 'earthquake'
                      AND lower(trim(value ->> 'province')) = lower(trim($1))
                      AND ($2::timestamptz IS NULL OR observed_at >= $2)
                      AND ($3::timestamptz IS NULL OR observed_at <= $3)
                      AND value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                ) AS province_magnitudes
                GROUP BY magnitude_band
                ORDER BY min(magnitude)
                """,
                province, observed_from, observed_to,
            )
        return {
            "summary": dict(summary),
            "timeline": [dict(row) for row in timeline],
            "magnitude_distribution": [dict(row) for row in magnitude_distribution],
        }


    async def earthquake_province_daily_comparison(
        self,
        provinces: list[str],
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        min_magnitude: float | None = None,
        max_magnitude: float | None = None,
        min_depth_km: float | None = None,
        max_depth_km: float | None = None,
        location_query: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return UTC daily earthquake counts for selected provinces and active filters."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    value ->> 'province' AS province,
                    (observed_at AT TIME ZONE 'UTC')::date::text AS date,
                    count(*)::bigint AS event_count
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND lower(trim(value ->> 'province')) = ANY($1::text[])
                  AND value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                  AND ($4::float8 IS NULL OR (
                    value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'magnitude')::float8 >= $4
                  ))
                  AND ($5::float8 IS NULL OR (
                    value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'magnitude')::float8 <= $5
                  ))
                  AND ($6::float8 IS NULL OR value ->> 'depth_km' IS NULL OR (
                    value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'depth_km')::float8 >= $6
                  ))
                  AND ($7::float8 IS NULL OR value ->> 'depth_km' IS NULL OR (
                    value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'depth_km')::float8 <= $7
                  ))
                  AND ($8::text IS NULL OR concat_ws(' ',
                    value ->> 'province', value ->> 'district', value ->> 'location'
                  ) ILIKE '%' || $8 || '%')
                GROUP BY value ->> 'province', (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC, province ASC
                """,
                [name.strip().lower() for name in provinces], observed_from, observed_to,
                min_magnitude, max_magnitude, min_depth_km, max_depth_km, location_query,
            )
        return [dict(row) for row in rows]


    async def earthquake_daily_timeline(
        self,
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        source_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate stored earthquake observations into UTC calendar days."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    (observed_at AT TIME ZONE 'UTC')::date::text AS date,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND ($1::text IS NULL OR source_id = $1)
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                GROUP BY (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC
                """,
                source_id, observed_from, observed_to,
            )
        return [dict(row) for row in rows]


    async def earthquake_spatial_density(
        self,
        *,
        source_id: str | None = None,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        grid_size: float = 10000,
        location_query: str | None = None,
        min_magnitude: float | None = None,
        max_magnitude: float | None = None,
        min_depth_km: float | None = None,
        max_depth_km: float | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate filtered earthquake points into equal-area metric cells (EPSG:6933)."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                WITH cells AS (
                    SELECT
                        ST_SnapToGrid(ST_Transform(location::geometry, 6933), $4) AS cell,
                        value
                    FROM observations
                    WHERE measurement_type = 'earthquake'
                      AND location IS NOT NULL
                      AND ($1::text IS NULL OR source_id = $1)
                      AND ($2::timestamptz IS NULL OR observed_at >= $2)
                      AND ($3::timestamptz IS NULL OR observed_at <= $3)
                      AND ($5::text IS NULL OR concat_ws(' ',
                          value ->> 'province', value ->> 'district', value ->> 'location'
                      ) ILIKE '%' || $5 || '%')
                      AND ($6::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision >= $6
                          ELSE false END)
                      AND ($7::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision <= $7
                          ELSE false END)
                      AND ($8::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision >= $8
                          ELSE false END)
                      AND ($9::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision <= $9
                          ELSE false END)
                )
                SELECT
                    ST_X(ST_Transform(ST_Centroid(cell), 4326)) AS longitude,
                    ST_Y(ST_Transform(ST_Centroid(cell), 4326)) AS latitude,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM cells
                GROUP BY cell
                ORDER BY event_count DESC, latitude, longitude
                """,
                source_id, observed_from, observed_to, grid_size, location_query,
                min_magnitude, max_magnitude, min_depth_km, max_depth_km,
            )
        return [dict(row) for row in rows]



    async def earthquake_daily_timeline(
        self,
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        source_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate stored earthquake observations into UTC calendar days."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    (observed_at AT TIME ZONE 'UTC')::date::text AS date,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND ($1::text IS NULL OR source_id = $1)
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                GROUP BY (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC
                """,
                source_id, observed_from, observed_to,
            )
        return [dict(row) for row in rows]


    async def earthquake_spatial_density(
        self,
        *,
        source_id: str | None = None,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        grid_size: float = 10000,
        location_query: str | None = None,
        min_magnitude: float | None = None,
        max_magnitude: float | None = None,
        min_depth_km: float | None = None,
        max_depth_km: float | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate filtered earthquake points into equal-area metric cells (EPSG:6933)."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                WITH cells AS (
                    SELECT
                        ST_SnapToGrid(ST_Transform(location::geometry, 6933), $4) AS cell,
                        value
                    FROM observations
                    WHERE measurement_type = 'earthquake'
                      AND location IS NOT NULL
                      AND ($1::text IS NULL OR source_id = $1)
                      AND ($2::timestamptz IS NULL OR observed_at >= $2)
                      AND ($3::timestamptz IS NULL OR observed_at <= $3)
                      AND ($5::text IS NULL OR concat_ws(' ',
                          value ->> 'province', value ->> 'district', value ->> 'location'
                      ) ILIKE '%' || $5 || '%')
                      AND ($6::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision >= $6
                          ELSE false END)
                      AND ($7::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision <= $7
                          ELSE false END)
                      AND ($8::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision >= $8
                          ELSE false END)
                      AND ($9::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision <= $9
                          ELSE false END)
                )
                SELECT
                    ST_X(ST_Transform(ST_Centroid(cell), 4326)) AS longitude,
                    ST_Y(ST_Transform(ST_Centroid(cell), 4326)) AS latitude,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM cells
                GROUP BY cell
                ORDER BY event_count DESC, latitude, longitude
                """,
                source_id, observed_from, observed_to, grid_size, location_query,
                min_magnitude, max_magnitude, min_depth_km, max_depth_km,
            )
        return [dict(row) for row in rows]

                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                  AND ($4::float8 IS NULL OR (
                    value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'magnitude')::float8 >= $4
                  ))
                  AND ($5::float8 IS NULL OR (
                    value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'magnitude')::float8 <= $5
                  ))
                  AND ($6::float8 IS NULL OR value ->> 'depth_km' IS NULL OR (
                    value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'depth_km')::float8 >= $6
                  ))
                  AND ($7::float8 IS NULL OR value ->> 'depth_km' IS NULL OR (
                    value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                    AND (value ->> 'depth_km')::float8 <= $7
                  ))
                  AND ($8::text IS NULL OR concat_ws(' ',
                    value ->> 'province', value ->> 'district', value ->> 'location'
                  ) ILIKE '%' || $8 || '%')
                GROUP BY value ->> 'province', (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC, province ASC
                """,
                [name.strip().lower() for name in provinces], observed_from, observed_to,
                min_magnitude, max_magnitude, min_depth_km, max_depth_km, location_query,
            )
        return [dict(row) for row in rows]


    async def earthquake_daily_timeline(
        self,
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        source_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate stored earthquake observations into UTC calendar days."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    (observed_at AT TIME ZONE 'UTC')::date::text AS date,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND ($1::text IS NULL OR source_id = $1)
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                GROUP BY (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC
                """,
                source_id, observed_from, observed_to,
            )
        return [dict(row) for row in rows]


    async def earthquake_spatial_density(
        self,
        *,
        source_id: str | None = None,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        grid_size: float = 10000,
        location_query: str | None = None,
        min_magnitude: float | None = None,
        max_magnitude: float | None = None,
        min_depth_km: float | None = None,
        max_depth_km: float | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate filtered earthquake points into equal-area metric cells (EPSG:6933)."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                WITH cells AS (
                    SELECT
                        ST_SnapToGrid(ST_Transform(location::geometry, 6933), $4) AS cell,
                        value
                    FROM observations
                    WHERE measurement_type = 'earthquake'
                      AND location IS NOT NULL
                      AND ($1::text IS NULL OR source_id = $1)
                      AND ($2::timestamptz IS NULL OR observed_at >= $2)
                      AND ($3::timestamptz IS NULL OR observed_at <= $3)
                      AND ($5::text IS NULL OR concat_ws(' ',
                          value ->> 'province', value ->> 'district', value ->> 'location'
                      ) ILIKE '%' || $5 || '%')
                      AND ($6::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision >= $6
                          ELSE false END)
                      AND ($7::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision <= $7
                          ELSE false END)
                      AND ($8::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision >= $8
                          ELSE false END)
                      AND ($9::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision <= $9
                          ELSE false END)
                )
                SELECT
                    ST_X(ST_Transform(ST_Centroid(cell), 4326)) AS longitude,
                    ST_Y(ST_Transform(ST_Centroid(cell), 4326)) AS latitude,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM cells
                GROUP BY cell
                ORDER BY event_count DESC, latitude, longitude
                """,
                source_id, observed_from, observed_to, grid_size, location_query,
                min_magnitude, max_magnitude, min_depth_km, max_depth_km,
            )
        return [dict(row) for row in rows]



    async def earthquake_daily_timeline(
        self,
        *,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        source_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate stored earthquake observations into UTC calendar days."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT
                    (observed_at AT TIME ZONE 'UTC')::date::text AS date,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM observations
                WHERE measurement_type = 'earthquake'
                  AND ($1::text IS NULL OR source_id = $1)
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                GROUP BY (observed_at AT TIME ZONE 'UTC')::date
                ORDER BY (observed_at AT TIME ZONE 'UTC')::date ASC
                """,
                source_id, observed_from, observed_to,
            )
        return [dict(row) for row in rows]


    async def earthquake_spatial_density(
        self,
        *,
        source_id: str | None = None,
        observed_from: datetime | None = None,
        observed_to: datetime | None = None,
        grid_size: float = 10000,
        location_query: str | None = None,
        min_magnitude: float | None = None,
        max_magnitude: float | None = None,
        min_depth_km: float | None = None,
        max_depth_km: float | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate filtered earthquake points into equal-area metric cells (EPSG:6933)."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                WITH cells AS (
                    SELECT
                        ST_SnapToGrid(ST_Transform(location::geometry, 6933), $4) AS cell,
                        value
                    FROM observations
                    WHERE measurement_type = 'earthquake'
                      AND location IS NOT NULL
                      AND ($1::text IS NULL OR source_id = $1)
                      AND ($2::timestamptz IS NULL OR observed_at >= $2)
                      AND ($3::timestamptz IS NULL OR observed_at <= $3)
                      AND ($5::text IS NULL OR concat_ws(' ',
                          value ->> 'province', value ->> 'district', value ->> 'location'
                      ) ILIKE '%' || $5 || '%')
                      AND ($6::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision >= $6
                          ELSE false END)
                      AND ($7::double precision IS NULL OR CASE
                          WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'magnitude')::double precision <= $7
                          ELSE false END)
                      AND ($8::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision >= $8
                          ELSE false END)
                      AND ($9::double precision IS NULL OR value ->> 'depth_km' IS NULL OR CASE
                          WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                          THEN (value ->> 'depth_km')::double precision <= $9
                          ELSE false END)
                )
                SELECT
                    ST_X(ST_Transform(ST_Centroid(cell), 4326)) AS longitude,
                    ST_Y(ST_Transform(ST_Centroid(cell), 4326)) AS latitude,
                    count(*)::bigint AS event_count,
                    max(CASE
                        WHEN value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'magnitude')::double precision
                    END) AS max_magnitude,
                    avg(CASE
                        WHEN value ->> 'depth_km' ~ '^-?[0-9]+([.][0-9]+)?$'
                        THEN (value ->> 'depth_km')::double precision
                    END) AS avg_depth_km
                FROM cells
                GROUP BY cell
                ORDER BY event_count DESC, latitude, longitude
                """,
                source_id, observed_from, observed_to, grid_size, location_query,
                min_magnitude, max_magnitude, min_depth_km, max_depth_km,
            )
        return [dict(row) for row in rows]
