#!/bin/bash
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_USER" <<-EOSQL
    -- 1. Create the role
    CREATE ROLE $APP_USER WITH LOGIN PASSWORD '$APP_PASSWORD';

    -- 2. Create the database
    CREATE DATABASE astatine OWNER $APP_USER ENCODING = 'UTF8' CONNECTION LIMIT = 100 IS_TEMPLATE = false;

    -- 3. Security: Strip default rights
    REVOKE ALL ON DATABASE astatine FROM PUBLIC;
    GRANT CONNECT ON DATABASE astatine TO $APP_USER;

    -- 4. SWITCH to the new database to apply table/schema permissions
    \c astatine

    -- 5. Grant schema rights
    GRANT ALL ON SCHEMA public TO $APP_USER;

    -- 6. Important: Future-proof permissions
    -- This ensures that tables created by 'postgres' (root) are usable by the app
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO $APP_USER;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO $APP_USER;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO $APP_USER;

    -- 7. If tables ALREADY exist, grant rights to them now
    GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO $APP_USER;
    GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO $APP_USER;
    GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO $APP_USER;
EOSQL