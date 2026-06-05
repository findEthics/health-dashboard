CREATE TABLE samples (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sample_type TEXT NOT NULL CHECK (sample_type IN ('heart_rate', 'step_interval')),
    source_id TEXT NOT NULL,
    sample_time TIMESTAMPTZ NOT NULL,
    start_time TIMESTAMPTZ,
    end_time TIMESTAMPTZ,
    value_numeric NUMERIC(12,4) NOT NULL,
    unit TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}',
    UNIQUE(user_id, sample_type, source_id, sample_time)
);

CREATE INDEX idx_samples_user_type_time ON samples(user_id, sample_type, sample_time DESC);
