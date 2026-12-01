#!/usr/bin/env bash
set -euo pipefail

mkdir -p backups
STAMP=$(date +%Y%m%d_%H%M%S)
FILE="backups/wedding_platform_${STAMP}.sql.gz"

docker compose exec -T db pg_dump -U "${POSTGRES_USER:-wedding_platform}" "${POSTGRES_DB:-wedding_platform}" | gzip > "$FILE"

# 14 napnál régebbi helyi mentések törlése
find backups -name "wedding_platform_*.sql.gz" -mtime +14 -delete

# Opcionális off-site feltöltés Cloudflare R2-re (ha rclone be van állítva)
if command -v rclone >/dev/null 2>&1 && [ -n "${R2_BACKUP_REMOTE:-}" ]; then
  rclone copy "$FILE" "${R2_BACKUP_REMOTE}"
fi

echo "Backup elkészült: $FILE"
