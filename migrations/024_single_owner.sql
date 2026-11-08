-- Personal dashboard: one designated owner; preserve historical health records.
BEGIN;
CREATE TABLE IF NOT EXISTS public.personal_owner (
 singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
 user_id uuid NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE RESTRICT,
 created_at timestamptz NOT NULL DEFAULT now()
);
DO $$
DECLARE chosen uuid; matches integer;
BEGIN
 SELECT count(*), (array_agg(id))[1] INTO matches, chosen FROM public.users
 WHERE email = 'suhas.h.suresh@gmail.com';
 IF matches <> 1 THEN RAISE EXCEPTION 'Expected exactly one designated owner account'; END IF;
 IF EXISTS (SELECT 1 FROM public.personal_owner WHERE user_id <> chosen) THEN
  RAISE EXCEPTION 'Owner already registered to another account';
 END IF;
 INSERT INTO public.personal_owner(singleton,user_id) VALUES (true,chosen) ON CONFLICT DO NOTHING;
 UPDATE public.users SET is_active = (id=chosen);
 DELETE FROM public.app_sessions WHERE user_id <> chosen;
 UPDATE public.mcp_tokens SET revoked_at=coalesce(revoked_at,now()) WHERE user_id <> chosen;
 UPDATE public.oauth_connections SET status='revoked' WHERE user_id <> chosen;
 UPDATE public.job_queue SET status='dead',completed_at=now(),last_error='Non-owner job disabled'
 WHERE status IN ('pending','running') AND payload_json ? 'user_id'
 AND payload_json->>'user_id' <> chosen::text;
END $$;
ALTER TABLE public.user_profiles ADD COLUMN IF NOT EXISTS step_goal integer CHECK (step_goal > 0);
CREATE OR REPLACE FUNCTION public.enforce_personal_user() RETURNS trigger LANGUAGE plpgsql
SET search_path = public, pg_temp AS $$
BEGIN
 IF TG_OP = 'INSERT' OR NEW.is_active THEN
  IF NOT EXISTS (SELECT 1 FROM public.personal_owner WHERE user_id=NEW.id) THEN
   RAISE EXCEPTION 'Only the designated owner may be admitted';
  END IF;
 END IF;
 IF TG_OP='UPDATE' AND EXISTS (SELECT 1 FROM public.personal_owner WHERE user_id=OLD.id)
 AND (NEW.google_subject_id IS DISTINCT FROM OLD.google_subject_id OR NEW.email IS DISTINCT FROM OLD.email) THEN
  RAISE EXCEPTION 'Owner identity is immutable; explicit recovery required';
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS enforce_personal_user ON public.users;
CREATE TRIGGER enforce_personal_user BEFORE INSERT OR UPDATE ON public.users
FOR EACH ROW EXECUTE FUNCTION public.enforce_personal_user();
-- OAuth uses an UPDATE of the registered row, never an UPSERT/INSERT.
CREATE OR REPLACE FUNCTION public.enforce_personal_credential() RETURNS trigger LANGUAGE plpgsql
SET search_path = public, pg_temp AS $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM public.personal_owner p JOIN public.users u ON u.id=p.user_id
                WHERE u.id=NEW.user_id AND u.is_active) THEN
  RAISE EXCEPTION 'Owner credential required';
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS owner_only_token ON public.mcp_tokens;
CREATE TRIGGER owner_only_token BEFORE INSERT ON public.mcp_tokens FOR EACH ROW EXECUTE FUNCTION public.enforce_personal_credential();
DROP TRIGGER IF EXISTS owner_only_session ON public.app_sessions;
CREATE TRIGGER owner_only_session BEFORE INSERT ON public.app_sessions FOR EACH ROW EXECUTE FUNCTION public.enforce_personal_credential();
DO $$
DECLARE t record; p record; f record;
BEGIN
 FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='public' LOOP
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t.tablename);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t.tablename);
  FOR p IN SELECT policyname FROM pg_policies WHERE schemaname='public' AND tablename=t.tablename LOOP
   EXECUTE format('DROP POLICY %I ON public.%I',p.policyname,t.tablename);
  END LOOP;
  EXECUTE format('REVOKE ALL ON public.%I FROM anon, authenticated',t.tablename);
 END LOOP;
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc
 WHERE pronamespace='public'::regnamespace AND proname IN
 ('claim_job','complete_job','fail_job','heartbeat_job','reap_completed_jobs','search_user_memories',
  'enforce_personal_user','enforce_personal_credential') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC, anon, authenticated',f.signature);
  EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO service_role',f.signature);
 END LOOP;
END $$;
GRANT ALL ON public.personal_owner TO service_role;
NOTIFY pgrst, 'reload schema';
COMMIT;
