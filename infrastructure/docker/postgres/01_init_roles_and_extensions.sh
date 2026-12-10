#!/usr/bin/env bash
set -euo pipefail

APP_USER="${POSTGRES_APP_USER:-contentos_app}"
APP_PASSWORD="${POSTGRES_APP_PASSWORD:-dev_app_local_only}"
DB_NAME="${POSTGRES_DB:-contentos}"
MIGRATOR_USER="${POSTGRES_MIGRATOR_USER:-contentos_migrator}"

psql -v ON_ERROR_STOP=1 --username "$MIGRATOR_USER" --dbname "$DB_NAME" <<-EOSQL
    -- Enable pgvector extension idempotently
    CREATE EXTENSION IF NOT EXISTS vector;

    -- Create non-superuser, NOBYPASSRLS application role if not present
    DO \$\$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${APP_USER}') THEN
            EXECUTE format(
                'CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION',
                '${APP_USER}',
                '${APP_PASSWORD}'
            );
        END IF;
    END
    \$\$;

    -- Harden public schema so only migrator owns/alters DDL
    REVOKE CREATE ON SCHEMA public FROM PUBLIC;
    GRANT CONNECT ON DATABASE "${DB_NAME}" TO "${APP_USER}";
    GRANT USAGE ON SCHEMA public TO "${APP_USER}";

    -- Default DML privileges on tables/sequences created by migrator
    ALTER DEFAULT PRIVILEGES FOR ROLE "${MIGRATOR_USER}" IN SCHEMA public
        GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "${APP_USER}";
    ALTER DEFAULT PRIVILEGES FOR ROLE "${MIGRATOR_USER}" IN SCHEMA public
        GRANT USAGE, SELECT ON SEQUENCES TO "${APP_USER}";
EOSQL
