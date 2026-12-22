# Bedienungsanleitung neu erzeugen
Text: `anleitung.html`, Ergebnis: `frontend/Bedienungsanleitung.pdf`. Braucht Playwright (Chromium), poppler-utils und die App auf Port 8099 mit einer **leeren Testdatenbank** (Admin `admin` / `pw123456`, `COOKIE_SECURE=0`), nie den echten Server:

    python3 beispieldaten.py .     # erfundene Beispieldaten, PDFs, ids.json
    for k in wagenliste bremszettel zugvorbereitung abstellung; do pdftoppm -r 80 -f 1 -l 1 -singlefile -png $k.pdf bilder/pdf-$k; done
    node bilder.js .               # Bildschirmfotos nach bilder/
    node pdf.js
