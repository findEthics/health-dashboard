CREATE TABLE assistant_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    run_type TEXT NOT NULL
        CHECK (run_type IN ('morning_brief', 'weekly_coach', 'chat_reply', 'chart_explainer')),
    input_json JSONB NOT NULL DEFAULT '{}',
    context_json JSONB NOT NULL DEFAULT '{}',
    output_text TEXT NOT NULL,
    model_name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_assistant_runs_user_id ON assistant_runs(user_id, created_at DESC);
