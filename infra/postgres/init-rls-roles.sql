-- =============================================================================
-- BeeSync PostgreSQL 16 Role Split for Kernel-Enforced Multi-Tenant RLS
-- Runs automatically on Docker Postgres initialization.
-- =============================================================================

-- Runtime application role: CANNOT bypass Row-Level Security (NOBYPASSRLS)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'beesync_app') THEN
        CREATE ROLE beesync_app
            LOGIN
            PASSWORD 'beesync_app_dev_pass'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE beesync TO beesync_app;
GRANT USAGE ON SCHEMA public TO beesync_app;

-- Automatically grant DML permissions on all future tables/sequences created by beesync_migrator
ALTER DEFAULT PRIVILEGES FOR ROLE beesync_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO beesync_app;

ALTER DEFAULT PRIVILEGES FOR ROLE beesync_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO beesync_app;
