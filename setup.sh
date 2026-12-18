#!/usr/bin/env bash
# Wagenliste – Einrichtung auf dem Server (Erstinstallation, wiederholbar)
#
#   ./setup.sh            geführte Installation
#   ./setup.sh --secrets  GitHub-Actions-Secrets erneut anzeigen
#
# Läuft als normaler Benutzer mit Docker-Rechten (nicht als root empfohlen).
# Kann auch allein auf den Server kopiert werden: dann holt es das Repo selbst (Bootstrap).
set -euo pipefail

REPO_SSH_DEFAULT="git@github.com:Matze441984/wagenliste.git"
REPO_KEY="$HOME/.ssh/wagenliste_repo"          # nur lesen: Server -> GitHub (git pull)
DEPLOY_KEY="$HOME/.ssh/wagenliste_deploy"      # GitHub Actions -> Server (nur deploy.sh)
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; C=$'\e[36m'; N=$'\e[0m'
step() { printf '\n%s== %s ==%s\n' "$B$C" "$*" "$N"; }
ok()   { printf '%s✓%s %s\n' "$G" "$N" "$*"; }
warn() { printf '%s!%s %s\n' "$Y" "$N" "$*"; }
die()  { printf '%s✗ %s%s\n' "$R" "$*" "$N" >&2; exit 1; }
rand() { openssl rand -base64 96 | tr -dc 'A-Za-z0-9' | head -c "$1" || true; }

ask() {  # ask VAR "Frage" "Vorschlag"
  local var="$1" q="$2" def="${3:-}" a
  read -r -p "$q${def:+ [$def]}: " a || true
  printf -v "$var" '%s' "${a:-$def}"
}
ask_yn() {  # ask_yn "Frage" j|n  -> Rückgabe 0 = ja
  local q="$1" def="${2:-j}" a hint="J/n"; [[ "$def" == n ]] && hint="j/N"
  read -r -p "$q [$hint]: " a || true; a="${a:-$def}"
  [[ "$a" =~ ^[JjYy] ]]
}
ask_secret() {  # ask_secret VAR "Frage" -> Enter = generieren
  local var="$1" q="$2" a
  read -r -s -p "$q (Enter = sicheres Passwort generieren): " a || true; echo
  if [[ -z "$a" ]]; then a="$(rand 20)"; GENERATED_PW=1; fi
  while [[ ${#a} -lt 8 ]]; do read -r -s -p "Mindestens 8 Zeichen: " a || true; echo; done
  printf -v "$var" '%s' "$a"
}
need() { command -v "$1" >/dev/null 2>&1 || die "'$1' fehlt – bitte installieren ($2)."; }
free_port() { local p="$1"; while (ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$p$"); do p=$((p+1)); done; echo "$p"; }
get_env() { grep -E "^$1=" "$SELF/.env" 2>/dev/null | head -1 | cut -d= -f2- || true; }
state_get() { grep -E "^$1=" "$SELF/.setup-state" 2>/dev/null | head -1 | cut -d= -f2- || true; }
state_set() { touch "$SELF/.setup-state"; chmod 600 "$SELF/.setup-state"; sed -i "/^$1=/d" "$SELF/.setup-state"; echo "$1=$2" >> "$SELF/.setup-state"; }

# ---------------------------------------------------------------- GitHub-Actions-Secrets
print_secrets() {
  local host port user dir hostkey repo
  host="$(state_get DEPLOY_HOST)"; port="$(state_get DEPLOY_PORT)"; user="$(id -un)"; dir="$SELF"
  [[ -f "$DEPLOY_KEY" ]] || die "Kein Deploy-Schlüssel vorhanden – erst ./setup.sh ohne Option ausführen."
  local entry="$host"; [[ "$port" != 22 ]] && entry="[$host]:$port"
  local kl=""
  if [[ -r /etc/ssh/ssh_host_ed25519_key.pub ]]; then kl="$(cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
  else kl="$(ssh-keyscan -t ed25519 -p "$port" 127.0.0.1 2>/dev/null | grep -v '^#' | head -1 | cut -d' ' -f2,3 || true)"; fi
  if [[ -n "$kl" ]]; then hostkey="$entry $kl"
  else warn "SSH-Hostschlüssel nicht lesbar – bitte von außen 'ssh-keyscan -t ed25519 -p $port $host' ausführen und die Ausgabezeile als DEPLOY_KNOWN_HOSTS eintragen."
       hostkey="<Ausgabe von: ssh-keyscan -t ed25519 -p $port $host>"; fi
  repo="$(git -C "$SELF" remote get-url origin 2>/dev/null | sed -E 's#.*github[^:/]*[:/]##; s#\.git$##' || true)"
  local out="$HOME/wagenliste-github-secrets.txt"
  {
    echo "GitHub-Actions-Secrets für ${repo:-<owner/repo>}"
    echo "Eintragen unter: GitHub -> Repo -> Settings -> Secrets and variables -> Actions -> New repository secret"
    echo
    echo "--- DEPLOY_HOST ---";        echo "$host"
    echo "--- DEPLOY_PORT ---";        echo "$port"
    echo "--- DEPLOY_USER ---";        echo "$user"
    echo "--- DEPLOY_KNOWN_HOSTS ---"; echo "$hostkey"
    echo "--- DEPLOY_SSH_KEY (kompletter Inhalt inkl. BEGIN/END-Zeilen) ---"; cat "$DEPLOY_KEY"
    echo "--- Ende ---"
  } > "$out"; chmod 600 "$out"
  step "GitHub-Actions-Secrets"
  cat "$out"
  echo
  ok "Auch gespeichert in $out (Rechte 600) – nach dem Eintragen löschen: shred -u $out"
  warn "Der private Schlüssel gehört nur in GitHub-Secrets. Er ist auf dem Server auf deploy.sh beschränkt (kein Login, kein Port-Forwarding)."
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1 && [[ -n "$repo" ]]; then
    if ask_yn "Mit 'gh' (angemeldet) die Secrets direkt in $repo setzen?" j; then
      gh secret set DEPLOY_HOST -R "$repo" -b "$host"; gh secret set DEPLOY_PORT -R "$repo" -b "$port"
      gh secret set DEPLOY_USER -R "$repo" -b "$user"; gh secret set DEPLOY_KNOWN_HOSTS -R "$repo" -b "$hostkey"
      gh secret set DEPLOY_SSH_KEY -R "$repo" < "$DEPLOY_KEY"; ok "Secrets in GitHub gesetzt"
    fi
  fi
  echo
  echo "Deploy auslösen: GitHub -> Actions -> „Deploy (manuell)“ -> Run workflow (oder: gh workflow run deploy.yml -f branch=main)"
}

if [[ "${1:-}" == "--secrets" ]]; then print_secrets; exit 0; fi

# ---------------------------------------------------------------- 0. Voraussetzungen
step "Voraussetzungen prüfen"
[[ $EUID -eq 0 ]] && warn "Du bist root. Besser einen eigenen Benutzer in der Gruppe 'docker' verwenden (z. B. 'wagenliste')."
for t in git openssl curl ssh-keygen; do need "$t" "apt install $t"; done
need docker "https://docs.docker.com/engine/install/"
docker compose version >/dev/null 2>&1 || die "'docker compose' (Plugin v2) fehlt."
docker info >/dev/null 2>&1 || die "Kein Zugriff auf Docker. Benutzer in Gruppe 'docker' aufnehmen (sudo usermod -aG docker $USER) und neu anmelden."
ok "git, openssl, curl, ssh-keygen, docker compose vorhanden"

# ---------------------------------------------------------------- 1. Repo-Zugriff (Server -> GitHub, nur lesen)
setup_repo_key() {
  install -m 700 -d "$HOME/.ssh"
  if [[ ! -f "$REPO_KEY" ]]; then ssh-keygen -q -t ed25519 -N "" -C "wagenliste-server-readonly" -f "$REPO_KEY"; ok "Repo-Schlüssel erzeugt"; fi
  if ! grep -q "Host github-wagenliste" "$HOME/.ssh/config" 2>/dev/null; then
    { echo; echo "Host github-wagenliste"; echo "  HostName github.com"; echo "  User git"; echo "  IdentityFile $REPO_KEY"
      echo "  IdentitiesOnly yes"; echo "  StrictHostKeyChecking accept-new"; } >> "$HOME/.ssh/config"; chmod 600 "$HOME/.ssh/config"
  fi
}
repo_slug_from_url() { sed -E 's#^(https://github.com/|git@github[^:]*:)##; s#\.git$##' <<<"$1"; }
wait_repo_access() {  # $1 = slug
  [[ "${SKIP_REPO_CHECK:-0}" == 1 ]] && return 0
  until git ls-remote "git@github-wagenliste:$1.git" >/dev/null 2>&1; do
    echo; echo "Dieser öffentliche Schlüssel muss als Deploy Key (nur lesen) ins Repo:"
    echo "  GitHub -> $1 -> Settings -> Deploy keys -> Add deploy key  (Haken „Allow write access“ NICHT setzen)"
    echo; cat "$REPO_KEY.pub"; echo
    read -r -p "Eingetragen? Enter zum Testen (oder 'q' zum Abbrechen): " a || true; [[ "$a" == q ]] && die "Abgebrochen."
  done
  ok "Zugriff auf $1 funktioniert"
}

if [[ ! -f "$SELF/docker-compose.yml" ]]; then
  step "Bootstrap: Repository holen"
  ask REPO_URL "Repository (SSH-URL)" "$REPO_SSH_DEFAULT"
  SLUG="$(repo_slug_from_url "$REPO_URL")"
  ask INSTALL_DIR "Installationsverzeichnis" "$HOME/wagenliste"
  setup_repo_key; wait_repo_access "$SLUG"
  [[ -e "$INSTALL_DIR/.git" ]] || git clone "git@github-wagenliste:$SLUG.git" "$INSTALL_DIR"
  exec "$INSTALL_DIR/setup.sh"
fi
cd "$SELF"
step "Repository"
ORIGIN="$(git remote get-url origin 2>/dev/null || true)"
if [[ -n "$ORIGIN" ]]; then
  SLUG="$(repo_slug_from_url "$ORIGIN")"
  if [[ "$ORIGIN" != git@github-wagenliste:* ]]; then
    if ask_yn "Für späteres 'git pull' einen reinen Lese-Schlüssel (Deploy Key) einrichten und origin darauf umstellen?" j; then
      setup_repo_key; wait_repo_access "$SLUG"; git remote set-url origin "git@github-wagenliste:$SLUG.git"; ok "origin -> git@github-wagenliste:$SLUG.git"
    fi
  fi
  ok "Repo: $SLUG ($(git rev-parse --short HEAD 2>/dev/null || echo '-'))"
else warn "Kein git-origin gefunden – deploy.sh (git pull) funktioniert so nicht."; fi

# ---------------------------------------------------------------- 2. Konfiguration (.env)
GENERATED_PW=0; ADMIN_PW_SHOWN=""
step "Konfiguration"
if [[ -f .env ]] && ask_yn ".env existiert bereits – vorhandene Werte behalten?" j; then
  APP_PORT="$(get_env APP_PORT)"; APP_PORT="${APP_PORT:-8080}"; ok ".env bleibt unverändert"
  DOMAIN="$(state_get DOMAIN)"; COOKIE="$(get_env COOKIE_SECURE)"
else
  DEF_DOMAIN="wagenliste.eihsing360.de"
  ask DOMAIN "Domain, unter der die App erreichbar sein soll" "$DEF_DOMAIN"
  ask APP_PORT "Lokaler Port (nur 127.0.0.1, dahinter der Plesk-/nginx-Proxy)" "$(free_port 8080)"
  [[ "$APP_PORT" =~ ^[0-9]{2,5}$ ]] || die "Ungültiger Port"
  if ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$APP_PORT$" && ! docker compose ps 2>/dev/null | grep -q app; then die "Port $APP_PORT ist belegt."; fi
  ask ADMIN_USER "Benutzername des ersten Admins" "admin"
  ask_secret ADMIN_PASSWORD "Passwort für $ADMIN_USER"; [[ $GENERATED_PW == 1 ]] && ADMIN_PW_SHOWN="$ADMIN_PASSWORD"
  if ask_yn "HTTPS vor der App (Plesk mit Let's Encrypt)? Nur dann dürfen Login-Cookies „secure“ sein" j; then COOKIE=1; else COOKIE=0; warn "Ohne HTTPS nur für lokale Tests verwenden!"; fi
  DB_PASSWORD="$(rand 32)"; SECRET_KEY="$(rand 64)"
  umask 077
  cat > .env <<EOF
DB_PASSWORD=$DB_PASSWORD
SECRET_KEY=$SECRET_KEY
ADMIN_USER=$ADMIN_USER
ADMIN_PASSWORD=$ADMIN_PASSWORD
APP_PORT=$APP_PORT
COOKIE_SECURE=$COOKIE
EOF
  chmod 600 .env; ok ".env geschrieben (Rechte 600; DB-Passwort und SECRET_KEY zufällig erzeugt)"
  state_set DOMAIN "$DOMAIN"
fi

# ---------------------------------------------------------------- 3. Start
step "Container bauen und starten"
docker compose up -d --build
echo -n "Warte auf die App "
for i in $(seq 1 45); do
  if curl -fsS "http://127.0.0.1:${APP_PORT}/healthz" >/dev/null 2>&1; then echo; ok "App läuft auf 127.0.0.1:${APP_PORT}"; UP=1; break; fi
  echo -n "."; sleep 2
done
[[ "${UP:-0}" == 1 ]] || { echo; docker compose logs --tail=40 app; die "App startet nicht – Logs siehe oben."; }
chmod +x deploy.sh backup.sh 2>/dev/null || true

# ---------------------------------------------------------------- 4. Backup
step "Datenbank-Backup"
if ask_yn "Tägliches Backup (pg_dump, 14 Tage Aufbewahrung) per Cron einrichten?" j; then
  ask BK_TIME "Uhrzeit (HH:MM)" "03:15"
  [[ "$BK_TIME" =~ ^([01]?[0-9]|2[0-3]):([0-5][0-9])$ ]] || die "Ungültige Uhrzeit"
  H="${BK_TIME%%:*}"; M="${BK_TIME##*:}"
  ( crontab -l 2>/dev/null | grep -v "$SELF/backup.sh" || true; echo "$((10#$M)) $((10#$H)) * * * $SELF/backup.sh >> $SELF/backups/backup.log 2>&1" ) | crontab -
  mkdir -p backups; ok "Cron eingerichtet ($BK_TIME täglich, Ablage in $SELF/backups) – Backups zusätzlich extern sichern!"
fi

# ---------------------------------------------------------------- 5. Deploy über GitHub Actions
step "Deploy über GitHub Actions"
if ask_yn "SSH-Schlüssel und Secrets für manuelles Deployment über GitHub Actions erzeugen?" j; then
  DEF_HOST="${DOMAIN:-$(hostname -f 2>/dev/null || hostname)}"
  ask D_HOST "Server-Adresse für SSH (Hostname oder IP, von GitHub aus erreichbar)" "$DEF_HOST"
  DEF_PORT="$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true)"; DEF_PORT="${DEF_PORT:-22}"
  ask D_PORT "SSH-Port" "$DEF_PORT"; [[ "$D_PORT" =~ ^[0-9]{1,5}$ ]] || die "Ungültiger Port"
  install -m 700 -d "$HOME/.ssh"
  if [[ ! -f "$DEPLOY_KEY" ]]; then ssh-keygen -q -t ed25519 -N "" -C "github-actions-wagenliste" -f "$DEPLOY_KEY"; ok "Deploy-Schlüssel erzeugt"; else ok "Deploy-Schlüssel vorhanden – wird weiterverwendet"; fi
  PUB="$(cut -d' ' -f1,2 "$DEPLOY_KEY.pub")"
  touch "$HOME/.ssh/authorized_keys"; chmod 600 "$HOME/.ssh/authorized_keys"
  sed -i "\|github-actions-wagenliste|d" "$HOME/.ssh/authorized_keys"
  echo "command=\"$SELF/deploy.sh\",restrict $PUB github-actions-wagenliste" >> "$HOME/.ssh/authorized_keys"
  ok "Schlüssel in ~/.ssh/authorized_keys eingetragen – darf nur $SELF/deploy.sh ausführen"
  state_set DEPLOY_HOST "$D_HOST"; state_set DEPLOY_PORT "$D_PORT"
  print_secrets
else
  warn "Übersprungen – später mit ./setup.sh --secrets nachholen (erzeugt den Schlüssel nur im Setup-Lauf)."
fi

# ---------------------------------------------------------------- 6. Proxy / Zusammenfassung
step "Noch zu tun: HTTPS-Proxy (Plesk)"
cat <<EOF
1. Plesk: Domain ${DOMAIN:-<domain>} anlegen, SSL/TLS mit Let's Encrypt aktivieren, „Dauerhafte SEO-sichere 301-Weiterleitung von HTTP auf HTTPS“ an.
2. Domain -> Apache & nginx-Einstellungen -> „Zusätzliche nginx-Anweisungen“ (Proxy-Modus für Apache aus, nginx-only ist am einfachsten):

   location / {
       proxy_pass http://127.0.0.1:${APP_PORT};
       proxy_set_header Host \$host;
       proxy_set_header X-Real-IP \$remote_addr;
       proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto \$scheme;
       client_max_body_size 5m;
   }

3. Aufruf: https://${DOMAIN:-<domain>}  – Login mit dem Admin aus der Einrichtung, danach unter „Benutzer“ die Kollegen anlegen.
EOF
if [[ -n "$ADMIN_PW_SHOWN" ]]; then
  echo; printf '%sAdmin-Zugang (einmalig angezeigt, jetzt notieren und nach dem ersten Login unter „Konto“ ändern):%s\n  Benutzer: %s\n  Passwort: %s\n' "$B" "$N" "$(get_env ADMIN_USER)" "$ADMIN_PW_SHOWN"
fi
echo; ok "Fertig. Updates: GitHub Actions „Deploy (manuell)“ oder auf dem Server ./deploy.sh"
