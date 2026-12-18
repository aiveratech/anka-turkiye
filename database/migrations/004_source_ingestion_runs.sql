-- Durable audit history for source ingestion attempts.
CREATE TABLE IF NOT EXISTS source_ingestion_runs (
    run_id UUID PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES data_sources(source_id),
    operation TEXT NOT NULL CHECK (length(trim(operation)) > 0),
    status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'partial', 'failed')),
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    records_fetched INTEGER NOT NULL DEFAULT 0 CHECK (records_fetched >= 0),
    records_inserted INTEGER NOT NULL DEFAULT 0 CHECK (records_inserted >= 0),
    error_code TEXT,
    error_message TEXT,
    duration_ms BIGINT CHECK (duration_ms IS NULL OR duration_ms >= 0),
    request_id TEXT,
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    CHECK (
        (status = 'running' AND completed_at IS NULL)
        OR (status <> 'running' AND completed_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS source_ingestion_runs_source_started_idx
    ON source_ingestion_runs (source_id, started_at DESC);
CREATE INDEX IF NOT EXISTS source_ingestion_runs_status_started_idx
    ON source_ingestion_runs (status, started_at DESC);

COMMENT ON TABLE source_ingestion_runs IS
    'Append-oriented audit history for ANKA source ingestion attempts; not an upstream health probe.';
