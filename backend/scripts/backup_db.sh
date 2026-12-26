#!/usr/bin/env bash
# Non-destructive PostgreSQL + PostGIS backup script for LOCAL FALCON V3.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
CONTAINER_NAME="${PG_CONTAINER:-local-falcon-v3-prod-postgis}"
DB_NAME="${POSTGRES_DB:-local_falcon_v3}"
DB_USER="${POSTGRES_USER:-local_falcon_prod}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "$BACKUP_DIR"
OUT_FILE="$BACKUP_DIR/${DB_NAME}_${TIMESTAMP}.dump"

echo "Creating compressed custom-format dump: $OUT_FILE"
docker exec -t "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$OUT_FILE"
echo "Backup complete ($(du -h "$OUT_FILE" | cut -f1))."

# Retain backups for 14 days by default
find "$BACKUP_DIR" -name "${DB_NAME}_*.dump" -type f -mtime +14 -delete
