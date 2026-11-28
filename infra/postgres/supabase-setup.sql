-- =============================================================================
-- BeeSync Supabase PostgreSQL Setup (Run once in Supabase SQL Editor)
-- Creates the restricted runtime role `beesync_app` (NOBYPASSRLS) so PostgreSQL
-- enforces tenant isolation at the database kernel level even on Supabase.
-- =============================================================================

-- 1. Create restricted runtime role (change the password before running!)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'beesync_app') THEN
        CREATE ROLE beesync_app
            LOGIN
            PASSWORD 'CHANGE_ME_STRONG_RUNTIME_PASSWORD'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOBYPASSRLS;
    END IF;
END
$$;

-- 2. Grant schema usage & DML on current and future public tables
GRANT USAGE ON SCHEMA public TO beesync_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO beesync_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO beesync_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO beesync_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO beesync_app;

-- 3. In your .env:
--    DATABASE_MIGRATOR_URL = Supabase 'postgres' connection string (used for migrate)
--    DATABASE_URL          = Same host/db, using user 'beesync_app' & password above
