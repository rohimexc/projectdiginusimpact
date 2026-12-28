#!/usr/bin/env bash
# Script Backup Database PostgreSQL untuk DigiHub WA
# Jalankan via cron harian: 0 2 * * * /var/www/digihub-wa/deploy/backup_db.sh

set -euo pipefail

BACKUP_DIR="/var/backups/digihub-wa"
DB_NAME="digihub_wa_db"
DB_USER="digihub_user"
TIMESTAMP="$(date +%Y-%m-%d_%H-%M-%S)"
OUTPUT_FILE="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.sql.gz"

mkdir -p "${BACKUP_DIR}"

pg_dump -U "${DB_USER}" -h 127.0.0.1 "${DB_NAME}" | gzip > "${OUTPUT_FILE}"

# Hapus backup lebih lama dari 14 hari
find "${BACKUP_DIR}" -type f -name "*.sql.gz" -mtime +14 -delete

echo "[OK] Backup tersimpan di ${OUTPUT_FILE}"
