#!/usr/bin/env bash
# Run ONCE, right after the first `up -d db`, before starting the rest. The database is first created with throw-away passwords
# (docker/initdb.sql); this sets the real ones from .env (DB_OWNER_PW, DB_APP_PW, DB_SYSTEM_PW).
set -euo pipefail
cd "$(dirname "$0")/.."; set -a; . ./.env; set +a
: "${DB_OWNER_PW:?}" "${DB_APP_PW:?}" "${DB_SYSTEM_PW:?}"
C="docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml"
$C exec -T db psql -U propsaas_owner -d propsaas -v ON_ERROR_STOP=1 <<SQL
ALTER ROLE propsaas_app    PASSWORD '${DB_APP_PW}';
ALTER ROLE propsaas_system PASSWORD '${DB_SYSTEM_PW}';
ALTER ROLE propsaas_owner  PASSWORD '${DB_OWNER_PW}';
SQL
echo "Database passwords set."
