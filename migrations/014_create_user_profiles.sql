-- Create user_profiles table for AI personalization
-- Stores user schedule, goals, sleep preferences, and other profile data

CREATE TABLE user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    -- weekly_schedule shape: {"monday": {"active": true, "workout_type": "run", "notes": ""}, ...}
    weekly_schedule JSONB NOT NULL DEFAULT '{}',
    -- short_term_goals shape: [{"goal": "Run 5k", "target_date": "2026-07-01", "notes": ""}]
    short_term_goals JSONB NOT NULL DEFAULT '[]',
    -- long_term_goals shape: [{"goal": "Sub 2hr half marathon", "target_date": "2027-01-01", "notes": ""}]
    long_term_goals JSONB NOT NULL DEFAULT '[]',
    sleep_goal_hours NUMERIC(4,2),
    wake_time TIME,
    bedtime TIME,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_user_profiles_user_id ON user_profiles(user_id);
