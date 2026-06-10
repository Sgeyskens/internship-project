#!/bin/bash
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_USER" <<-EOSQL
    -- 1. Create the role
    CREATE ROLE $APP_USER WITH LOGIN PASSWORD '$APP_PASSWORD';

    -- 2. Create the database
    CREATE DATABASE $APP_DB_NAME OWNER $APP_USER ENCODING = 'UTF8' CONNECTION LIMIT = 100 IS_TEMPLATE = false;

    -- 3. Security: Strip default rights
    REVOKE ALL ON DATABASE $APP_DB_NAME FROM PUBLIC;
    GRANT CONNECT ON DATABASE $APP_DB_NAME TO $APP_USER;

    -- 4. SWITCH to the new database to apply table/schema permissions
    \c $APP_DB_NAME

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

# --- 8. Execute the schema script against the APP database ---
# Since we renamed it to .sql.init, the entrypoint won't run it automatically.
# We run it manually here so it's executed against the correct database.
echo "Populating database '$APP_DB_NAME' with schema..."
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$APP_DB_NAME" -f /docker-entrypoint-initdb.d/01-init.sql.init
echo "Database population complete!"
