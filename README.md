# Wagenliste (Rohfassung)

Web-App zum Schreiben von Wagenlisten mit PDF-Export: Wagenliste, Bremszettel, Meldezettel Abstellung, Meldezettel Zugvorbereitung.
Zentrale Wagen-/Lok-Datenbank (PostgreSQL), Benutzerkonten (Admin/Benutzer), Schadcode-Suche (AVV Anlage 9, Stand 1.1.2026).

## Erstinstallation auf dem Server (empfohlen)
    ./setup.sh            # geführt: Domain, Port, Admin, Backup-Cron, SSH-Schlüssel + GitHub-Secrets
    ./setup.sh --secrets  # GitHub-Actions-Secrets erneut anzeigen
Das Skript erzeugt die `.env` (zufällige DB-/Secret-Werte), startet die Container, richtet optional ein tägliches
Backup ein und zeigt die Secrets für das manuelle Deployment (GitHub -> Actions -> „Deploy (manuell)“) an:
`DEPLOY_HOST`, `DEPLOY_PORT`, `DEPLOY_USER`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_SSH_KEY`.
Der Deploy-Schlüssel ist per `command=` auf `deploy.sh` beschränkt (kein Login, keine Weiterleitungen).
Updates von Hand: `./deploy.sh [branch]`.

## Start (Docker, manuell)
    cp .env.example .env      # Passwörter setzen, SECRET_KEY: openssl rand -hex 32
    docker compose up -d --build
App läuft auf 127.0.0.1:8080. Davor einen HTTPS-Proxy setzen (Plesk: Docker-Proxy-Regel bzw. nginx-Zusatzdirektive
`proxy_pass http://127.0.0.1:8080;`). Ohne HTTPS nur lokal testen mit `COOKIE_SECURE=0`.
Erster Login: ADMIN_USER / ADMIN_PASSWORD aus der .env, danach unter „Benutzer“ Kollegen anlegen.
Backup: `docker compose exec db pg_dump -U wagenliste wagenliste > backup.sql`

## Funktionen
- Wagen/Loks mit Prüfziffer-Kontrolle (ungültige Nummer wird nicht gespeichert), Bremsart fest / Lastwechsel / automatisch
- Schadnotizen am Wagen (offen/behoben, wer/wann), Warnung beim Einstellen eines Wagens mit offenem Schaden
- Zug zusammenstellen, sortieren, als Vorlage kopieren; Summen, Bremshundertstel, fehlende Bremshundertstel
- Handbremse: bodenbedienbar → „(H)“, bühnenbedient → „H“, plus Festhaltekraft in kN in den Bemerkungen
- Abstellzettel: nur Wagenzug (ohne Lok); mehr als 10 Wagen → weitere Blätter
- Schadcode-Stichwortsuche mit Katalogseite und Ausfüllhilfe (Muster K/M/R1/U nur zur Ansicht, nicht druckbar)

## Bekannte Grenzen der Rohfassung
- PDF-Erzeugung läuft auf dem Server (Internetverbindung nötig). Offline verfügbar: App-Oberfläche und Schadcode-Suche.
  Offline-Bearbeiten von Zügen mit späterer Synchronisation ist noch nicht eingebaut.
- Keine Erforderliche-Sicherungsmittel-Berechnung (nur Summe der vorhandenen Festhaltekraft).
- Katalog: Maßnahmen-Spalte automatisch aus dem PDF gelesen, bei mehrzeiligen Einträgen evtl. unvollständig → immer Katalogseite prüfen.
- Nur DB-Vordrucke, kein ÖBB/CZ, keine GCU-Broker-Übermittlung.

## Katalog neu erzeugen
    python3 tools/build_catalog.py <GCU-Damages-Codes.xlsx> <AVV-Anlage9.pdf>   # braucht poppler-utils

## CSV-Import/Export der Wagen (nur Admin)
Unter „Wagen" gibt es **CSV exportieren** und **CSV importieren**. Format: Semikolon, UTF-8, Dezimalkomma (öffnet direkt in Excel).
Zuordnung über die Wagennummer: bekannte Nummer = Änderung, unbekannte = neuer Wagen. Es wird nie gelöscht, Schäden bleiben unberührt.
Der Import zeigt erst eine Vorschau (neu / geändert / Fehler); bei Fehlern wird nichts importiert. Spalten dürfen fehlen
(z. B. nur `Wagennummer;Bemerkung`) – dann werden nur diese Felder geändert. Wagennummer in Excel als Text lassen (mit Leerzeichen, wie exportiert).
