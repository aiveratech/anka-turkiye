-- ANKA Türkiye: initial PostgreSQL + PostGIS schema
-- Apply with a migration runner using a role allowed to install PostGIS.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS data_sources (
    source_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL CHECK (length(trim(display_name)) > 0),
    license_ref TEXT NOT NULL CHECK (length(trim(license_ref)) > 0),
    attribution TEXT NOT NULL CHECK (length(trim(attribution)) > 0),
    terms_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS observations (
    observation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES data_sources(source_id),
    source_record_id TEXT,
    observed_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    measurement_type TEXT NOT NULL CHECK (length(trim(measurement_type)) > 0),
    value JSONB NOT NULL,
    unit TEXT,
    location GEOGRAPHY(POINT, 4326),
    quality TEXT NOT NULL DEFAULT 'unverified'
        CHECK (quality IN ('verified', 'partial', 'unverified', 'stale')),
    license_ref TEXT NOT NULL CHECK (length(trim(license_ref)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT observation_coordinate_pair CHECK (
        (location IS NULL) OR ST_SRID(location::geometry) = 4326
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS observations_source_record_uidx
    ON observations (source_id, source_record_id)
    WHERE source_record_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS observations_observed_at_idx
    ON observations (observed_at DESC);
CREATE INDEX IF NOT EXISTS observations_source_time_idx
    ON observations (source_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS observations_type_time_idx
    ON observations (measurement_type, observed_at DESC);
CREATE INDEX IF NOT EXISTS observations_location_gix
    ON observations USING GIST (location);

COMMENT ON TABLE data_sources IS
    'Registered public or permissioned data sources and their attribution metadata.';
COMMENT ON TABLE observations IS
    'Canonical, source-attributed observations. Coordinates use WGS84 / EPSG:4326.';
