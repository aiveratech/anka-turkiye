"""Async PostgreSQL persistence adapter for ANKA observations."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import asyncpg


def _database_datetime(value: datetime | str) -> datetime:
    """Convert canonical ISO timestamps back to timezone-aware datetime values."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise TypeError("database timestamp must be a datetime or ISO-8601 string")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("database timestamp must include a timezone")
    return value.astimezone(timezone.utc)


class ObservationRepository:
    """Persistence adapter. Expects database migrations 001 and 002 to be applied."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def create_ingestion_run(self, run: dict[str, Any]) -> dict[str, Any]:
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                INSERT INTO source_ingestion_runs
                    (run_id, source_id, operation, status, started_at, request_id, parameters)
                VALUES ($1, $2, $3, 'running', $4, $5, $6::jsonb)
                RETURNING *
                """,
                run["run_id"], run["source_id"], run["operation"], run["started_at"],
                run.get("request_id"), json.dumps(run.get("parameters", {})),
            )
        return dict(row)

    async def finish_ingestion_run(self, run_id: str, result: dict[str, Any]) -> dict[str, Any] | None:
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                UPDATE source_ingestion_runs
                SET status = $2, completed_at = $3, records_fetched = $4,
                    records_inserted = $5, error_code = $6, error_message = $7,
                    duration_ms = $8
                WHERE run_id = $1 AND status = 'running'
                RETURNING *
                """,
                run_id, result["status"], result["completed_at"],
                result.get("records_fetched", 0), result.get("records_inserted", 0),
                result.get("error_code"), result.get("error_message"),
                result.get("duration_ms"),
            )
        return dict(row) if row else None

    async def list_ingestion_runs(
        self, *, source_id: str | None = None, limit: int = 50, offset: int = 0
    ) -> dict[str, Any]:
        async with self._pool.acquire() as connection:
            total = await connection.fetchval(
                """
                SELECT count(*)::bigint
                FROM source_ingestion_runs
                WHERE ($1::text IS NULL OR source_id = $1)
                """,
                source_id,
            )
            rows = await connection.fetch(
                """
                SELECT run_id, source_id, operation, status, started_at, completed_at,
                    records_fetched, records_inserted, error_code, error_message,
                    duration_ms, request_id, parameters
                FROM source_ingestion_runs
                WHERE ($1::text IS NULL OR source_id = $1)
                ORDER BY started_at DESC, run_id DESC
                LIMIT $2 OFFSET $3
                """,
                source_id, limit, offset,
            )
        items = []
        for row in rows:
            item = dict(row)
            if isinstance(item.get("parameters"), str):
                item["parameters"] = json.loads(item["parameters"])
            items.append(item)
        return {"data": items, "total": total}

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
                _database_datetime(observation["observed_at"]),
                _database_datetime(observation["ingested_at"]),
                observation["measurement_type"], json.dumps(observation["value"]),
                observation.get("unit"), longitude, latitude,
                observation["quality"], observation["license_ref"],
            )
        return dict(row)

    async def upsert_source_granule(self, granule: dict[str, Any]) -> dict[str, Any]:
        """Persist the immutable source checksum and conversion manifest for a granule."""
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                INSERT INTO source_granules (
                    source_id, granule_id, source_file, source_sha256, product,
                    acquisition_at, grid, sampling, quality_status, feature_count,
                    conversion_metadata
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb)
                ON CONFLICT (source_id, granule_id) DO UPDATE SET
                    source_file = EXCLUDED.source_file,
                    source_sha256 = EXCLUDED.source_sha256,
                    product = EXCLUDED.product,
                    acquisition_at = EXCLUDED.acquisition_at,
                    grid = EXCLUDED.grid,
                    sampling = EXCLUDED.sampling,
                    quality_status = EXCLUDED.quality_status,
                    feature_count = EXCLUDED.feature_count,
                    conversion_metadata = EXCLUDED.conversion_metadata,
                    updated_at = now()
                WHERE source_granules.source_sha256 = EXCLUDED.source_sha256
                RETURNING source_id, granule_id, source_file, source_sha256,
                    product, acquisition_at, grid, sampling, quality_status,
                    feature_count, conversion_metadata, ingested_at, updated_at
                """,
                granule["source_id"], granule["granule_id"], granule["source_file"],
                granule["source_sha256"], granule["product"], granule["acquisition_at"],
                granule["grid"], granule.get("sampling"), granule["quality_status"],
                granule["feature_count"], json.dumps(granule.get("conversion_metadata", {})),
            )
        if row is None:
            raise ValueError("granule identity already exists with a different source_sha256")
        return dict(row)

    async def ingest_source_granule(
        self,
        source: dict[str, Any],
        granule: dict[str, Any],
        observations: list[dict[str, Any]],
    ) -> int:
        """Atomically persist a granule manifest and its observations.

        A granule identity is immutable: a repeated identity may refresh derived
        metadata only when the original source checksum matches.
        """
        async with self._pool.acquire() as connection:
            async with connection.transaction():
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
                manifest_row = await connection.fetchrow(
                    """
                    INSERT INTO source_granules (
                        source_id, granule_id, source_file, source_sha256, product,
                        acquisition_at, grid, sampling, quality_status, feature_count,
                        conversion_metadata
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb)
                    ON CONFLICT (source_id, granule_id) DO UPDATE SET
                        source_file = EXCLUDED.source_file,
                        product = EXCLUDED.product,
                        acquisition_at = EXCLUDED.acquisition_at,
                        grid = EXCLUDED.grid,
                        sampling = EXCLUDED.sampling,
                        quality_status = EXCLUDED.quality_status,
                        feature_count = EXCLUDED.feature_count,
                        conversion_metadata = EXCLUDED.conversion_metadata,
                        updated_at = now()
                    WHERE source_granules.source_sha256 = EXCLUDED.source_sha256
                    RETURNING granule_id
                    """,
                    granule["source_id"], granule["granule_id"], granule["source_file"],
                    granule["source_sha256"], granule["product"], granule["acquisition_at"],
                    granule["grid"], granule.get("sampling"), granule["quality_status"],
                    granule["feature_count"], json.dumps(granule.get("conversion_metadata", {})),
                )
                if manifest_row is None:
                    raise ValueError("granule identity already exists with a different source_sha256")

                for observation in observations:
                    geometry = observation.get("geometry")
                    longitude, latitude = geometry["coordinates"] if geometry else (None, None)
                    await connection.execute(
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
                        """,
                        observation["source_id"], observation.get("source_record_id"),
                        _database_datetime(observation["observed_at"]),
                        _database_datetime(observation["ingested_at"]),
                        observation["measurement_type"], json.dumps(observation["value"]),
                        observation.get("unit"), longitude, latitude,
                        observation["quality"], observation["license_ref"],
                    )
        return len(observations)

    async def get_source_granule(self, source_id: str, granule_id: str) -> dict[str, Any] | None:
        """Fetch a single granule provenance manifest."""
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                SELECT source_id, granule_id, source_file, source_sha256,
                    product, acquisition_at, grid, sampling, quality_status,
                    feature_count, conversion_metadata, ingested_at, updated_at
                FROM source_granules
                WHERE source_id = $1 AND granule_id = $2
                """,
                source_id, granule_id,
            )
        if row is None:
            return None
        result = dict(row)
        if isinstance(result.get("conversion_metadata"), str):
            result["conversion_metadata"] = json.loads(result["conversion_metadata"])
        return result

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
        offset: int = 0,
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
                LIMIT $8 OFFSET $9
                """,
                source_id, measurement_type, observed_from, observed_to, province,
                min_magnitude, max_magnitude, limit, offset,
            )
        return [dict(row) for row in rows]

    async def source_observability(self) -> dict[str, Any]:
        """Stored coverage only; not an upstream connectivity test."""
        async with self._pool.acquire() as connection:
            rows = await connection.fetch("""
                SELECT source_id, count(*)::bigint AS record_count,
                    max(observed_at) AS newest_observed_at, max(ingested_at) AS last_ingested_at
                FROM observations
                WHERE source_id IN ('afad-earthquake', 'nasa-modis-mod35-l2')
                GROUP BY source_id
            """)
            granules = await connection.fetch("""
                SELECT count(*)::bigint AS granule_count, max(ingested_at) AS last_ingested_at
                FROM source_granules WHERE source_id = 'nasa-modis-mod35-l2'
            """)
        result = {row["source_id"]: dict(row) for row in rows}
        result["nasa-modis-mod35-l2"] = {**result.get("nasa-modis-mod35-l2", {}),
            "granule_count": granules["granule_count"], "manifest_last_ingested_at": granules["last_ingested_at"]}
        return result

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
                  AND value ->> 'magnitude' ~ '^-?[0-9]+([.][0-9]+)?$'
                  AND ($2::timestamptz IS NULL OR observed_at >= $2)
                  AND ($3::timestamptz IS NULL OR observed_at <= $3)
                  AND ($4::float8 IS NULL OR (
                    (value ->> 'magnitude')::float8 >= $4
                  ))
                  AND ($5::float8 IS NULL OR (
                    (value ->> 'magnitude')::float8 <= $5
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
