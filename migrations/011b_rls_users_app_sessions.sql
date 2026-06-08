ALTER TABLE users ENABLE ROW LEVEL SECURITY;

CREATE POLICY "users_own_data" ON users
    FOR ALL USING (id = current_setting('app.current_user_id', TRUE)::UUID);

CREATE POLICY "users_own_data" ON app_sessions
    FOR ALL USING (user_id = current_setting('app.current_user_id', TRUE)::UUID);
