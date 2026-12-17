"""Async PostgreSQL persistence adapter for ANKA observations."""

from __future__ import annotations

import json
from typing import Any

import asyncpg


class ObservationRepository:
    """Persistence adapter. Expects database schema migration 001 to be applied."""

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
        longitude, latitude = (geometry["coordinates"] if geometry else (None, None))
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
                ORDER BY observed_at DESC, observation_id DESC
                LIMIT $3
                """,
                source_id, measurement_type, limit,
            )
        return [dict(row) for row in rows]
