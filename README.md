# Wagenliste (Rohfassung)

Web-App zum Schreiben von Wagenlisten mit PDF-Export: Wagenliste, Bremszettel, Meldezettel Abstellung, Meldezettel Zugvorbereitung.
Zentrale Wagen-/Lok-Datenbank (PostgreSQL), Benutzerkonten mit Rollen, Schadcode-Suche (AVV Anlage 9, Stand 1.1.2026).

Bedienungsanleitung mit Bildern: `frontend/Bedienungsanleitung.pdf`, in der App unter „Hilfe“ (neu erzeugen: `docs/anleitung/README.md`).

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
`proxy_pass http://127.0.0.1:8080;`). Der Proxy muss `proxy_set_header X-Real-IP $remote_addr;` setzen, sonst lässt sich
die Login-Sperre (10 Fehlversuche in 5 Minuten pro Adresse) umgehen; `setup.sh` zeigt die vollständige nginx-Konfiguration. Ohne HTTPS nur lokal testen mit `COOKIE_SECURE=0`.
Erster Login: ADMIN_USER / ADMIN_PASSWORD aus der .env, danach unter „Benutzer“ Kollegen anlegen.
Backup: `docker compose exec db pg_dump -U wagenliste wagenliste > backup.sql`

## Funktionen
- Wagen/Loks mit Prüfziffer-Kontrolle (ungültige Nummer wird nicht gespeichert), Bremsart fest / Lastwechsel / automatisch
- Schadnotizen am Wagen (offen/behoben, wer/wann), Warnung beim Einstellen eines Wagens mit offenem Schaden
- Rollen: Benutzer, Wagenmeister (zusätzlich Übersicht aller Schadmeldungen, Fahrzeuge im Abstellplan), Dispo (sieht alles, ändert den Abstellplan, legt neue Wagen und Loks an), Admin
- Züge bearbeitet nur der Ersteller (oder ein Admin). Andere sehen sie mit dem Recht „Alle Wagenlisten sehen“ (Benutzerverwaltung), Dispo und Admin immer
- Abschließen friert Stammdaten und Berechnung eines Zuges ein; Wieder öffnen wird protokolliert
- Startseite: Züge heute, offene Züge, Hinweise (z. B. fehlende Bremshundertstel), Wagen mit offenen Schäden
- Dispo-Ansicht (Rolle Dispo, Admin): Züge je Tag, mehrfach eingeplante Wagen, letzter Wagenstandort laut Meldezettel Abstellung
- Abstellplan Göppingen (ansehen: alle; Fahrzeuge eintragen: Dispo, Wagenmeister, Admin; Gleise, Weichen und Farben ändern: Dispo, Admin): Fahrzeuge auf Gleise setzen, umsetzen, sortieren, im Gleis frei verschieben (mit Lücken); eigene Farben je Fahrzeug oder Gruppe mit Bedeutung in der Legende; fremde Fahrzeuge nur mit Freitext und Länge; Vorschläge aus Meldezetteln
  Abstellung (Betriebsstelle Göppingen/TGO); Fahrzeuge abgeschlossener Züge gelten als „vermutlich abgefahren“, bis Dispo oder Wagenmeister bestätigt;
  Gleisauswahl, Bezeichnung, Nutzlänge; Weichenlage, Grundstellung und „nicht benutzbar“ (nur eigene Weichen, nicht die des Fahrdienstleiters); Verlauf. Zeichnung: `backend/gleisplan.py`.
  Reine Anzeige: stellt keine Weichen und ist kein Nachweis für ein freies Gleis
- Zugübersicht mit Filter nach Zugnummer, Wagennummer, Datum, Ersteller und Status
- Feste Gruppen (z. B. Maschinen aus mehreren Wagen, auch mit Lok): als Ganzes in Züge und Abstellplan einstellen, drehen, verschieben. Anlegen: alle Rollen, ändern und auflösen: alle außer Dispo
- Zug zusammenstellen, sortieren, als Vorlage kopieren; Summen, Bremshundertstel, fehlende Bremshundertstel
- Handbremse: bodenbedienbar → „(H)“, bühnenbedient → „H“, plus Festhaltekraft in kN in den Bemerkungen
- Abstellzettel: nur Wagenzug (ohne Lok); mehr als 10 Wagen → weitere Blätter
- Darstellung hell/dunkel unter „Konto“ (Standard: wie das Gerät, Auswahl gilt pro Gerät)
- Schadcode-Stichwortsuche mit Katalogseite und Ausfüllhilfe (Muster K/M/R1/U nur zur Ansicht, nicht druckbar)

## Bekannte Grenzen der Rohfassung
- PDF-Erzeugung läuft auf dem Server (Internetverbindung nötig). Offline verfügbar: App-Oberfläche und Schadcode-Suche.
  Offline-Bearbeiten von Zügen mit späterer Synchronisation ist noch nicht eingebaut.
- Keine Erforderliche-Sicherungsmittel-Berechnung (nur Summe der vorhandenen Festhaltekraft).
- Katalog: Maßnahmen-Spalte automatisch aus dem PDF gelesen, bei mehrzeiligen Einträgen evtl. unvollständig → immer Katalogseite prüfen.
- Nur DB-Vordrucke, kein ÖBB/CZ, keine GCU-Broker-Übermittlung.

## Katalog neu erzeugen
    python3 tools/build_catalog.py <GCU-Damages-Codes.xlsx> <AVV-Anlage9.pdf>   # braucht poppler-utils

## Wagen-Tabelle und CSV-Import (nur Admin)
Unter „Wagen": **CSV exportieren**, **CSV importieren** und **Tabellenansicht**. Format: Semikolon, UTF-8, Dezimalkomma (öffnet direkt in Excel).
Der Import lädt die CSV in einen Tabelleneditor: jede Zelle ist bearbeitbar, die Zeilen werden live geprüft (neu / geändert / unverändert / Fehler mit Grund),
Filter nach Status, Sammelbearbeitung für markierte Zeilen, Zeilen entfernen/hinzufügen, „Korrigierte CSV laden". Übernommen werden nur gültige neue/geänderte Zeilen.
Zuordnung über die Wagennummer; es wird nie gelöscht, Schäden bleiben unberührt. Spalten dürfen in der CSV fehlen (z. B. nur `Wagennummer;Bemerkung`).
Die Tabellenansicht ist derselbe Editor mit allen Wagen aus der Datenbank (dort ist auch das Ändern der Wagennummer möglich). Wagennummer in Excel als Text lassen.
