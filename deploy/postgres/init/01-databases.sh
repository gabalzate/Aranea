#!/bin/sh
# Runs only when the official PostgreSQL image initializes an empty data volume.
set -eu

psql --set=ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=app_database="$POSTGRES_DB" \
    --set=app_user="$ARANEA_APP_USER" \
    --set=app_password="$ARANEA_APP_PASSWORD" \
    --set=metabase_database="$METABASE_DB_NAME" \
    --set=metabase_user="$METABASE_DB_USER" \
    --set=metabase_password="$METABASE_DB_PASSWORD" \
    --set=reader_user="$METABASE_READER_USER" \
    --set=reader_password="$METABASE_READER_PASSWORD" <<'SQL'
CREATE ROLE :"app_user" LOGIN PASSWORD :'app_password';
ALTER DATABASE :"app_database" OWNER TO :"app_user";
CREATE EXTENSION IF NOT EXISTS vector;

CREATE ROLE :"metabase_user" LOGIN PASSWORD :'metabase_password';
CREATE DATABASE :"metabase_database" OWNER :"metabase_user";
REVOKE ALL ON DATABASE :"metabase_database" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"metabase_database" TO :"metabase_user";

CREATE ROLE :"reader_user" LOGIN CONNECTION LIMIT 10 PASSWORD :'reader_password';
REVOKE ALL ON DATABASE :"app_database" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"app_database" TO :"app_user", :"reader_user";
GRANT USAGE ON SCHEMA public TO :"app_user", :"reader_user";
GRANT CREATE ON SCHEMA public TO :"app_user";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"app_user" IN SCHEMA public
    GRANT SELECT ON TABLES TO :"reader_user";

-- Defense in depth in addition to table-level read-only grants.
ALTER ROLE :"reader_user" IN DATABASE :"app_database"
    SET default_transaction_read_only = on;
ALTER ROLE :"reader_user" IN DATABASE :"app_database"
    SET statement_timeout = '30s';
SQL
