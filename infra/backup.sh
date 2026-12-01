#!/bin/sh
# Codzienny pg_dump do ./backups, usuwanie kopii starszych niż BACKUP_KEEP_DAYS.
# Kopię poza serwer (np. Backblaze B2 / S3) warto dodać przez rclone - patrz README.
set -eu
while true; do
  file="/backups/chess_coach_$(date -u +%Y%m%d_%H%M%S).sql.gz"
  if pg_dump --no-owner | gzip > "$file.tmp"; then
    mv "$file.tmp" "$file"
    echo "backup ok: $file"
  else
    rm -f "$file.tmp"
    echo "backup FAILED" >&2
  fi
  find /backups -name 'chess_coach_*.sql.gz' -mtime +"${BACKUP_KEEP_DAYS:-30}" -delete
  sleep 86400
done
