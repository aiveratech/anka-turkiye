-- MODIS granule-level provenance manifest.
-- Apply after 001_initial_postgis.sql and 002_earthquake_query_indexes.sql.
CREATE TABLE IF NOT EXISTS source_granules (
    source_id TEXT NOT NULL REFERENCES data_sources(source_id),
    granule_id TEXT NOT NULL CHECK (length(trim(granule_id)) > 0),
    source_file TEXT NOT NULL CHECK (length(trim(source_file)) > 0),
    source_sha256 CHAR(64) NOT NULL CHECK (source_sha256 ~ '^[0-9a-fA-F]{64}$'),
    product TEXT NOT NULL,
    acquisition_at TIMESTAMPTZ NOT NULL,
    grid TEXT NOT NULL,
    sampling TEXT,
    quality_status TEXT NOT NULL DEFAULT 'unverified',
    feature_count INTEGER NOT NULL CHECK (feature_count > 0),
    conversion_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_id, granule_id)
);

CREATE INDEX IF NOT EXISTS source_granules_acquisition_idx
    ON source_granules (acquisition_at DESC);
CREATE INDEX IF NOT EXISTS source_granules_sha256_idx
    ON source_granules (source_sha256);

COMMENT ON TABLE source_granules IS
    'Granule-level source identity, checksum, acquisition and conversion provenance for ingested satellite products.';
