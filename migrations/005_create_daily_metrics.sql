CREATE TABLE daily_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    metric_date DATE NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    steps_total INTEGER,
    steps_7d_avg NUMERIC(10,2),
    workout_count INTEGER,
    workout_minutes_total NUMERIC(8,2),
    sleep_minutes_total NUMERIC(8,2),
    sleep_session_count INTEGER,
    sleep_7d_avg NUMERIC(8,2),
    resting_heart_rate_avg NUMERIC(6,2),
    heart_rate_avg NUMERIC(6,2),
    heart_rate_max NUMERIC(6,2),
    weight_latest NUMERIC(8,3),
    weight_7d_avg NUMERIC(8,3),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, metric_date)
);

CREATE INDEX idx_daily_metrics_user_date ON daily_metrics(user_id, metric_date DESC);
