"""CSV-Export/Import der Wagen-Stammdaten (reine Funktionen, ohne DB).

Format: Semikolon-getrennt, UTF-8 (mit BOM), Dezimalkomma – so öffnet es Excel (DE) direkt.
Die Wagennummer wird mit Leerzeichen/Bindestrich ausgegeben, damit Excel sie als Text behält.
"""
import csv, io
from calc import digits, fmt_n

# (Spaltenname in der CSV, DB-Spalte, Typ)
COLS = [
    ('Wagennummer', 'nummer', 'nr'), ('Gattung', 'gattung', 'txt'), ('Achsen', 'achsen', 'int'),
    ('Laenge_m', 'laenge', 'num'), ('Eigengewicht_t', 'eigengewicht', 'num'), ('Bremsart', 'bremsart', 'art'),
    ('Bremsgewicht_fest_t', 'bw_fest', 'num'), ('Bremsgewicht_leer_t', 'bw_leer', 'num'),
    ('Bremsgewicht_beladen_t', 'bw_beladen', 'num'), ('Umstellgewicht_t', 'umstellgewicht', 'num'),
    ('Bremsgewicht_max_t', 'bw_max', 'num'), ('Bremssohle', 'sohle', 'sohle'), ('Scheibenbremse', 'scheibe', 'bool'),
    ('Handbremse', 'hb_art', 'hb'), ('Festhaltekraft_kN', 'hb_kn', 'num'), ('Vmax_kmh', 'vmax', 'int'),
    ('Einloesige_Bremse', 'einloesig', 'bool'), ('Bemerkung', 'bemerkung', 'txt'),
]
BY_NAME = {n.lower(): (db, t) for n, db, t in COLS}
REQUIRED = ('nummer', 'achsen', 'laenge', 'eigengewicht', 'bremsart')


def _num_out(v):
    if v is None:
        return ''
    f = float(v)
    return (str(int(f)) if f == int(f) else ('%.3f' % f).rstrip('0').rstrip('.')).replace('.', ',')


OPTS = {'art': ['fest', 'lastwechsel', 'automatisch'], 'sohle': ['', 'LL', 'K', 'GG'], 'hb': ['', 'boden', 'buehne'], 'bool': ['nein', 'ja']}


def spalten():
    return [{'name': n, 'db': db, 't': t, 'opt': OPTS.get(t)} for n, db, t in COLS]


def to_rec(r):
    """DB-Zeile -> dict {db-Spalte: Text} im CSV-Format."""
    hb = r.get('hb_art') or ('boden' if r.get('hb_boden') else ('buehne' if r.get('hb_kn') else ''))
    rec = {}
    for _, db, t in COLS:
        v = hb if db == 'hb_art' else r.get(db)
        if t == 'nr':
            rec[db] = fmt_n(v)
        elif t == 'bool':
            rec[db] = 'ja' if v else 'nein'
        elif t in ('num', 'int'):
            rec[db] = _num_out(v)
        else:
            rec[db] = '' if v is None else str(v)
    return rec


def to_csv(rows):
    out = io.StringIO()
    w = csv.writer(out, delimiter=';', lineterminator='\r\n')
    w.writerow([n for n, _, _ in COLS])
    for r in rows:
        rec = to_rec(r)
        w.writerow([rec[db] for _, db, _ in COLS])
    return '\ufeff' + out.getvalue()


def read_table(text):
    """Text -> (Spaltenköpfe, Zeilen als Listen). Trennzeichen wird erkannt (; , Tab)."""
    text = text.lstrip('\ufeff')
    first = text.split('\n', 1)[0]
    delim = max((';', ',', '\t'), key=first.count)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]
    if not rows:
        raise ValueError('Datei ist leer')
    return [h.strip() for h in rows[0]], rows[1:]


def _f(s):
    try:
        return float(s.replace(' ', '').replace(',', '.'))
    except ValueError:
        raise ValueError(f'„{s}" ist keine Zahl')


def convert(db, t, s):
    """Eine Zelle -> Wert für die DB-Spalte. Leer -> None bzw. Standardwert."""
    s = (s or '').strip()
    if t == 'txt':
        return s
    if t == 'bool':
        if s.lower() in ('ja', 'j', 'x', '1', 'true', 'wahr', 'yes'):
            return True
        if s.lower() in ('', 'nein', 'n', '0', 'false', 'falsch', 'no'):
            return False
        raise ValueError(f'„{s}" ist weder ja noch nein')
    if s == '':
        return None
    if t == 'nr':
        return s
    if t == 'int':
        f = _f(s)
        if f != int(f):
            raise ValueError(f'„{s}" ist keine ganze Zahl')
        return int(f)
    if t == 'num':
        return _f(s)
    if t == 'art':
        k = {'fest': 'fest', 'lastwechsel': 'lastwechsel', 'lw': 'lastwechsel', 'automatisch': 'automatisch', 'auto': 'automatisch'}.get(s.lower())
        if not k:
            raise ValueError(f'Bremsart „{s}" unbekannt (fest, lastwechsel, automatisch)')
        return k
    if t == 'sohle':
        k = {'': '', '-': '', '–': '', 'll': 'LL', 'k': 'K', 'gg': 'GG', 'grauguss': 'GG'}.get(s.lower())
        if k is None:
            raise ValueError(f'Bremssohle „{s}" unbekannt (LL, K, GG)')
        return k
    if t == 'hb':
        k = {'': '', 'keine': '', '-': '', 'boden': 'boden', 'bodenbedienbar': 'boden', '(h)': 'boden',
             'buehne': 'buehne', 'bühne': 'buehne', 'buehnenbedient': 'buehne', 'bühnenbedient': 'buehne', 'h': 'buehne'}.get(s.lower())
        if k is None:
            raise ValueError(f'Handbremse „{s}" unbekannt (keine, boden, buehne)')
        return k
    return s
