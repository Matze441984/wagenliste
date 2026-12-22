"""Gleisplan Göppingen für den Abstellplan: Zeichnung und Grundwerte.

Quellen: Betriebsstellengrafik DB InfraGO (06/2026) für 4–10, 17 und deren Nutzlängen, Lageplan Anschluss LW (12/2015) für den Rest.
Bezeichnung, Nutzlänge, Auswahl und Weichenlage werden in der App geändert und stehen in der Datenbank; hier nur der Anfangsstand.
"""
BF, AN, ST = ['Uhingen', 'Eislingen'], ['Bahnhof', 'Prellbock'], ['Prellbock', 'Bahnhof']

def _g(id, y, x0, x1, pfad, ri, laenge=None, aktiv=True):
    return dict(id=id, y=y, x0=x0, x1=x1, pfad=pfad, ri=ri, laenge=laenge, aktiv=aktiv)

# id, y, x-Bereich für Fahrzeuge und Beschriftung, Linienverlauf, Richtungen links/rechts
GLEISE = [
    _g('4', 60, 270, 820, 'M0 60H1800', BF, aktiv=False),
    _g('5', 110, 300, 610, 'M0 110H1800', BF, aktiv=False),
    _g('6', 160, 300, 612, 'M250 110L290 160H620L660 110', BF, aktiv=False),
    _g('7', 260, 298, 725, 'M290 260H740', BF, aktiv=False),
    _g('17', 200, 125, 235, 'M242 200H120M120 189V211', ST, 54, aktiv=False),
    _g('8', 360, 380, 645, 'M370 360H790', BF, 520),
    _g('9', 410, 420, 612, 'M410 410H620L660 360M590 410L630 460', BF, 504),
    _g('10', 460, 460, 600, 'M450 460H630', BF, 380),
    _g('30', 210, 946, 1126, 'M900 260L940 210H1130L1170 260', AN),
    _g('31', 260, 930, 1130, 'M870 260H1170', AN),
    _g('32', 310, 864, 1165, 'M830 310H1210', AN),
    _g('33', 360, 826, 1070, 'M790 360H1110', AN),
    _g('33a', 410, 885, 1064, 'M750 410H1070L1110 360', AN),
    _g('34a', 460, 916, 1060, 'M870 410L910 460H1080', AN),
    _g('34', 510, 916, 1034, 'M830 410L910 510H1040L1080 460', AN),
    _g('35', 560, 850, 1022, 'M830 560H1040', AN),
    _g('36', 610, 876, 994, 'M830 560L870 610H1000L1040 560', AN),
    _g('A', 160, 870, 1215, 'M820 160H1545', ['Bahnhof', 'Boller Gleis']),
    _g('A1', 210, 1455, 1531, 'M1410 260L1450 210H1535M1535 198V222', AN),
    _g('A2', 260, 1436, 1531, 'M1370 310L1410 260H1535M1535 248V272', AN),
    _g('A3', 310, 1400, 1531, 'M1350 310H1535M1535 298V322', AN),
    _g('A4', 360, 1396, 1531, 'M1350 310L1390 360H1535M1535 348V372', AN),
    _g('Boller Gleis', 460, 1655, 1786, 'M1545 160L1650 460H1790M1790 448V472', AN),
]
GL = {g['id']: g for g in GLEISE}

# Gemeinsame Verbindungen ohne eigene Gleisnummer: Verlauf, zugehörige Gleise (gestrichelt, wenn keines davon ausgewählt ist)
VERBINDUNGEN = [
    ('M60 60L100 110M115 110L155 60M890 60L930 110M980 110L1020 60M230 60L252 32M850 60L828 32', ['4', '5']),
    ('M170 110L370 360', ['7', '8', '9', '10', '17']), ('M370 360L410 410', ['9', '10']), ('M410 410L450 460', ['10']),
    ('M660 360L820 160', ['7', '8', '9']), ('M820 160L860 110', ['7', '8', '9', 'A']),
    ('M630 460H710', ['9', '10', '30', '31', '32', '33', '33a', '34', '34a', '35', '36']),
    ('M710 460L750 410', ['30', '31', '32', '33', '33a', '34', '34a']), ('M750 410L790 360', ['30', '31', '32', '33']),
    ('M790 360L830 310', ['30', '31', '32']), ('M830 310L870 260', ['30', '31']), ('M710 460H750L830 560', ['35', '36']),
    ('M1170 260L1250 360', ['30', '31', '32']), ('M1080 460L1160 360', ['34', '34a']), ('M1040 560L1200 360', ['35', '36']),
    ('M1110 360H1300M1300 348V372', ['30', '31', '32', '33', '33a', '34', '34a', '35', '36']),
    ('M1230 160L1350 310', ['A1', 'A2', 'A3', 'A4']),
]
TEXTE = [
    (4, 46, 'start', '◀ Uhingen'), (1796, 46, 'end', 'Eislingen ▶'), (1210, 145, 'end', 'Anschlussgleis Leonhard Weiss'),
    (1531, 392, 'end', 'Werkstatt / Waschhalle'), (1308, 352, 'start', '(42)'),
]

# Platz der Weichennummer neben den Linien: (dx, dy, Ausrichtung)
_OBEN, _UNTEN = (0, -13, 'middle'), (0, 24, 'middle')
NR = {
    '51': (-4, 20, 'end'), '61': (-10, -6, 'end'), '62': (-10, -8, 'end'), '63': (-10, -6, 'end'), '70': (-6, -8, 'end'), '67': (-10, 12, 'end'),
    '102': (12, 0, 'start'), '103': (12, 0, 'start'), '109': (12, 10, 'start'), '110': (12, 10, 'start'), 'L2': (-10, 14, 'end'), 'L3': (10, 17, 'start'),
    'L4': (-10, -6, 'end'), '68': _OBEN, '69': _OBEN, '106': _OBEN, '107': _OBEN, '108': _OBEN,
    'L1': _OBEN, '52': _UNTEN, '60': _UNTEN, '104': _UNTEN,
}

def _w(id, x, y, spitze, *schenkel, lage=None):
    return dict(id=id, x=x, y=y, nr=NR[id], spitze=spitze, schenkel=[dict(ri=r, text=t, ziel=z) for r, t, z in schenkel], lage=lage)

# id, Ort, Richtung der Weichenspitze, zwei Schenkel (Richtung, Beschriftung, nächste Weiche 'W…' oder Gleis 'G…' Richtung Westen).
# lage: 0/1 = Schenkel, None = nicht eingetragen. Vorbelegt ist nur der bestätigte Weg Gleis 36 – Prellbock.
WEICHEN = [
    _w('51', 590, 410, 'W', ('E', 'Gleis 9', None), ('SE', 'Weiche 52', None)),
    _w('52', 630, 460, 'E', ('W', 'Gleis 10', None), ('NW', 'Weiche 51 (Gleis 9)', None)),
    _w('60', 710, 460, 'W', ('E', '35/36', None), ('NE', '30–34', None)),
    _w('61', 750, 410, 'SW', ('E', '33a/34a/34', None), ('NE', '30–33', None)),
    _w('62', 790, 360, None, ('E', 'gerade (8–33, 61–63)', None), ('NE', 'Bogen (8–63, 61–33)', None)),
    _w('63', 830, 310, 'SW', ('E', 'Gleis 32', None), ('NE', '30/31', None)),
    _w('67', 830, 560, 'NW', ('E', 'Gleis 35', None), ('SE', 'Gleis 36', None)),
    _w('68', 830, 410, 'W', ('E', '33a/34a', None), ('SE', 'Gleis 34', None)),
    _w('69', 870, 410, 'W', ('E', 'Gleis 33a', None), ('SE', 'Gleis 34a', None)),
    _w('70', 900, 260, 'W', ('E', 'Gleis 31', None), ('NE', 'Gleis 30', None)),
    _w('102', 1170, 260, 'SE', ('W', 'Gleis 31', 'G31'), ('NW', 'Gleis 30', 'G30')),
    _w('103', 1210, 310, 'SE', ('W', 'Gleis 32', 'G32'), ('NW', '30/31', 'W102')),
    _w('104', 1250, 360, 'E', ('W', '33–36', 'W108'), ('NW', '30–32', 'W103'), lage=0),
    _w('106', 1110, 360, 'E', ('W', 'Gleis 33', 'G33'), ('SW', 'Gleis 33a', 'G33a')),
    _w('107', 1160, 360, 'E', ('W', '33/33a', 'W106'), ('SW', '34/34a', 'W109')),
    _w('108', 1200, 360, 'E', ('W', '33–34', 'W107'), ('SW', '35/36', 'W110'), lage=1),
    _w('109', 1080, 460, 'NE', ('W', 'Gleis 34a', 'G34a'), ('SW', 'Gleis 34', 'G34')),
    _w('110', 1040, 560, 'NE', ('W', 'Gleis 35', 'G35'), ('SW', 'Gleis 36', 'G36'), lage=1),
    # im Lageplan ohne Nummer
    _w('L1', 1230, 160, 'W', ('E', 'Boller Gleis', None), ('SE', 'Werkstatt / Waschhalle', None)),
    _w('L2', 1350, 310, 'NW', ('E', 'A1–A3', None), ('SE', 'A4', None)),
    _w('L3', 1370, 310, 'W', ('E', 'A3', None), ('NE', 'A1/A2', None)),
    _w('L4', 1410, 260, 'SW', ('E', 'A2', None), ('NE', 'A1', None)),
]
WE = {w['id']: w for w in WEICHEN}
PRELLBOCK_AB = '104'   # erste Weiche vom Prellbock (42) aus
