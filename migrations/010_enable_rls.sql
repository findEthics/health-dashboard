ALTER TABLE oauth_connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE sync_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE raw_health_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE samples ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_sessions ENABLE ROW LEVEL SECURITY;

CREATE POLICY "users_own_data" ON oauth_connections
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON sync_runs
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON raw_health_events
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON daily_metrics
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON sessions
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON samples
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON assistant_runs
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);
