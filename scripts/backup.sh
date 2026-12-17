#!/usr/bin/env bash
set -euo pipefail

# Config
DB_NAME="${DB_NAME:-meu_financeiro}"
DB_USER="${DB_USER:-meu_financeiro}"
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-5432}"
BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/backups/meu-financeiro}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
TS="$(date +%Y%m%d-%H%M%S)"
FILE="${BACKUP_DIR}/meu-financeiro-${TS}.dump"

mkdir -p "$BACKUP_DIR"

# expects ~/.pgpass or PGPASSWORD in environment
pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -Fc -f "$FILE" "$DB_NAME"

# retention
find "$BACKUP_DIR" -type f -name "meu-financeiro-*.dump" -mtime +"$RETENTION_DAYS" -delete

echo "Backup OK: $FILE"
