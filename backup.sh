#!/usr/bin/env bash
# Tägliches Datenbank-Backup (pg_dump, gzip). Behält die letzten 14 Dateien.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"; mkdir -p backups
F="backups/wagenliste-$(date +%F_%H%M).sql.gz"
docker compose exec -T db pg_dump -U wagenliste wagenliste | gzip > "$F"
ls -1t backups/wagenliste-*.sql.gz | tail -n +15 | xargs -r rm -f
echo "Backup: $F"
