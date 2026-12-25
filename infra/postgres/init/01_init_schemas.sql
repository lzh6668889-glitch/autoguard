-- AutoGuard PostgreSQL + pgvector initialization
-- Runs automatically on first container boot.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Layered schemas aligned with AutoGuard-Lake & AutoGuard-Copilot
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS quarantine;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS ai;

-- Least-privilege read-only role for Text-to-SQL & Agent queries
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'readonly_agent') THEN
        CREATE ROLE readonly_agent LOGIN PASSWORD 'readonly_dev_password_change_me';
    END IF;
END
$$;

-- Restrict readonly_agent to mart and ai schemas only, with a hard 5s statement timeout
REVOKE ALL ON SCHEMA public FROM readonly_agent;
GRANT USAGE ON SCHEMA mart, ai TO readonly_agent;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT ON TABLES TO readonly_agent;
ALTER DEFAULT PRIVILEGES IN SCHEMA ai GRANT SELECT ON TABLES TO readonly_agent;
ALTER ROLE readonly_agent SET statement_timeout = '5s';
