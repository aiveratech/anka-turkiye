-- ANKA Türkiye: ordered source/type pagination index
-- Supports stable deep-page reads for source-scoped observation feeds.
CREATE INDEX IF NOT EXISTS observations_source_type_time_id_idx
    ON observations (source_id, measurement_type, observed_at DESC, observation_id DESC);

COMMENT ON INDEX observations_source_type_time_id_idx IS
    'Supports source/type filtered observation pagination with deterministic time and identity ordering.';
