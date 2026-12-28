\set ON_ERROR_STOP on

-- Run after Django migrations. Required psql variables:
-- app_database, app_user, reader_user, reader_password.
-- Re-running is safe and rotates the reader password to reader_password.

SELECT format(
    'CREATE ROLE %I LOGIN CONNECTION LIMIT 10 PASSWORD %L',
    :'reader_user',
    :'reader_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'reader_user'
)
\gexec

ALTER ROLE :"reader_user" LOGIN CONNECTION LIMIT 10
    PASSWORD :'reader_password';
REVOKE ALL PRIVILEGES ON DATABASE :"app_database" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"app_database"
    TO :"app_user", :"reader_user";

-- Remove every direct/private-schema privilege, including bootstrap grants.
REVOKE ALL PRIVILEGES ON SCHEMA public FROM :"reader_user";
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM :"reader_user";
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM :"reader_user";
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"app_user" IN SCHEMA public
    REVOKE ALL PRIVILEGES ON TABLES FROM :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"app_user" IN SCHEMA public
    REVOKE ALL PRIVILEGES ON SEQUENCES FROM :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"app_user" IN SCHEMA public
    REVOKE ALL PRIVILEGES ON FUNCTIONS FROM :"reader_user";

-- The reader can resolve only the approved aggregate views.
REVOKE ALL PRIVILEGES ON SCHEMA analytics FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA analytics FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA analytics FROM :"reader_user";
GRANT USAGE ON SCHEMA analytics TO :"reader_user";
GRANT SELECT ON TABLE
    analytics.embudo,
    analytics.tiempos_cola,
    analytics.tasa_correccion,
    analytics.costo_por_diagnostico,
    analytics.reuso_acervo,
    analytics.uso_posterior
    TO :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"app_user" IN SCHEMA analytics
    REVOKE ALL PRIVILEGES ON TABLES FROM :"reader_user";

-- Defense in depth: read-only transactions and bounded dashboard queries.
ALTER ROLE :"reader_user" IN DATABASE :"app_database"
    SET default_transaction_read_only = on;
ALTER ROLE :"reader_user" IN DATABASE :"app_database"
    SET statement_timeout = '30s';
