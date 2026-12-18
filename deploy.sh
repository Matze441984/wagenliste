#!/usr/bin/env bash
# Deploy: holt den Stand aus GitHub und baut/startet die Container neu.
# Wird von GitHub Actions per SSH aufgerufen (Forced Command in authorized_keys, siehe setup.sh)
# und kann auch von Hand laufen:  ./deploy.sh [branch]
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"
BRANCH="${1:-${SSH_ORIGINAL_COMMAND:-main}}"
# Nur harmlose Branch-Namen zulassen (SSH_ORIGINAL_COMMAND kommt von außen)
[[ "$BRANCH" =~ ^[A-Za-z0-9._/-]{1,80}$ ]] || { echo "Ungültiger Branch-Name"; exit 1; }
[[ "$BRANCH" == "deploy" ]] && BRANCH=main   # Platzhalter-Befehl der Action
echo "==> Deploy von origin/$BRANCH in $DIR"
git fetch --prune origin "$BRANCH"
git checkout -q -B "$BRANCH" "origin/$BRANCH"
docker compose up -d --build --remove-orphans
PORT="$(grep -E '^APP_PORT=' .env | cut -d= -f2 || true)"; PORT="${PORT:-8080}"
for i in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1; then
    echo "==> App läuft (Commit $(git rev-parse --short HEAD))"; docker image prune -f >/dev/null; exit 0
  fi
  sleep 2
done
echo "!! App antwortet nicht – Logs:"; docker compose logs --tail=40 app; exit 1
