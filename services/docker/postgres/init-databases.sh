#!/bin/bash
# Creates the 5 service databases + owner roles from docs/platform-contract.md (dev passwords from .env).
set -euo pipefail

create_db() { # <db> <role> <password>
  local db="$1" role="$2" pw="$3"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${role}') THEN
    CREATE ROLE ${role} LOGIN PASSWORD '${pw}';
  ELSE
    ALTER ROLE ${role} PASSWORD '${pw}';
  END IF;
END
\$\$;
SELECT 'CREATE DATABASE ${db} OWNER ${role}' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${db}')\gexec
SQL
}

create_db catalog   catalog_app   "${CATALOG_DB_PASSWORD}"
create_db inventory inventory_app "${INVENTORY_DB_PASSWORD}"
create_db orders    order_app     "${ORDERS_DB_PASSWORD}"
create_db ledger    ledger_app    "${LEDGER_DB_PASSWORD}"
create_db audit     audit_app     "${AUDIT_DB_PASSWORD}"
echo "databases ready: catalog inventory orders ledger audit"
