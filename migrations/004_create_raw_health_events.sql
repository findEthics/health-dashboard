CREATE TABLE raw_health_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_system TEXT NOT NULL DEFAULT 'google_fitness',
    data_type TEXT NOT NULL,
    external_record_id TEXT NOT NULL,
    start_time TIMESTAMPTZ,
    end_time TIMESTAMPTZ,
    payload_json JSONB NOT NULL,
    hash TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, data_type, external_record_id)
);

CREATE INDEX idx_raw_health_events_user_data_type ON raw_health_events(user_id, data_type);
CREATE INDEX idx_raw_health_events_start_time ON raw_health_events(user_id, start_time DESC);
