"""Wagenliste – FastAPI-Backend (PostgreSQL, Login, Wagen/Loks/Schäden/Züge, PDF)."""
import os, re, hmac, hashlib, secrets, time, json, base64, ipaddress, threading, logging
from contextlib import asynccontextmanager
from typing import Optional
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.responses import FileResponse, Response as RawResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import calc, forms, wagon_csv, gleisplan

DB_URL = os.environ.get('DATABASE_URL', 'postgresql://wagenliste:wagenliste@db:5432/wagenliste')
SECRET = os.environ.get('SECRET_KEY', '')
if not SECRET:
    raise SystemExit('SECRET_KEY fehlt (siehe .env.example)')
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', '1') == '1'
FRONT = os.path.join(os.path.dirname(__file__), '..', 'frontend')
if not os.path.isdir(FRONT):
    FRONT = os.path.join(os.path.dirname(__file__), 'frontend')
pool: ConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id serial PRIMARY KEY, username text UNIQUE NOT NULL, name text NOT NULL, pw text NOT NULL,
  role text NOT NULL DEFAULT 'user', active boolean NOT NULL DEFAULT true);
CREATE TABLE IF NOT EXISTS wagons(
  id serial PRIMARY KEY, nummer text UNIQUE NOT NULL, gattung text, achsen int NOT NULL, laenge numeric NOT NULL,
  eigengewicht numeric NOT NULL, bremsart text NOT NULL DEFAULT 'fest', bw_fest numeric, bw_leer numeric, bw_beladen numeric,
  bw_max numeric, umstellgewicht numeric, sohle text, scheibe boolean NOT NULL DEFAULT false, hb_kn numeric,
  hb_boden boolean NOT NULL DEFAULT false, vmax int, einloesig boolean NOT NULL DEFAULT false, bemerkung text,
  updated_by text, updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS locos(
  id serial PRIMARY KEY, nummer text UNIQUE NOT NULL, gewicht numeric NOT NULL, achsen int, laenge numeric,
  bw jsonb NOT NULL DEFAULT '{}', hb_kn numeric, hb_boden boolean NOT NULL DEFAULT false, bemerkung text,
  updated_by text, updated_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE wagons ADD COLUMN IF NOT EXISTS hb_art text;
UPDATE wagons SET hb_art = CASE WHEN hb_boden THEN 'boden' WHEN hb_kn IS NOT NULL THEN 'buehne' ELSE '' END WHERE hb_art IS NULL;
UPDATE wagons SET hb_kn = NULL WHERE hb_art = '' AND hb_kn IS NOT NULL;
ALTER TABLE locos ADD COLUMN IF NOT EXISTS name text;
ALTER TABLE locos ADD COLUMN IF NOT EXISTS hb_art text;
UPDATE locos SET hb_art = CASE WHEN hb_kn IS NOT NULL THEN 'hand' ELSE '' END WHERE hb_art IS NULL;
CREATE TABLE IF NOT EXISTS damages(
  id serial PRIMARY KEY, wagon_id int NOT NULL REFERENCES wagons(id) ON DELETE CASCADE, text text NOT NULL, code text,
  status text NOT NULL DEFAULT 'offen', created_by text, created_at timestamptz NOT NULL DEFAULT now(),
  fixed_by text, fixed_at timestamptz);
CREATE TABLE IF NOT EXISTS trains(
  id serial PRIMARY KEY, titel text NOT NULL, data jsonb NOT NULL DEFAULT '{}', updated_by text, updated_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE users ADD COLUMN IF NOT EXISTS alle_listen boolean NOT NULL DEFAULT false;
ALTER TABLE trains ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'offen';
ALTER TABLE trains ADD COLUMN IF NOT EXISTS snapshot jsonb;
DO $$ BEGIN
  -- Einmalig: vorhandene Züge dem letzten Bearbeiter zuordnen, wenn der Name genau einem Benutzer gehört
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='trains' AND column_name='created_by_id') THEN
    ALTER TABLE trains ADD COLUMN created_by_id int REFERENCES users(id);
    UPDATE trains t SET created_by_id=u.id FROM users u WHERE u.name=t.updated_by AND (SELECT count(*) FROM users x WHERE x.name=t.updated_by)=1;
  END IF;
END $$;
CREATE TABLE IF NOT EXISTS train_log(
  id serial PRIMARY KEY, train_id int NOT NULL REFERENCES trains(id) ON DELETE CASCADE, aktion text NOT NULL, wer text, am timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS plan_stand(
  id serial PRIMARY KEY, wagon_id int UNIQUE REFERENCES wagons(id) ON DELETE CASCADE, loco_id int UNIQUE REFERENCES locos(id) ON DELETE CASCADE,
  gleis text NOT NULL, pos int NOT NULL, seit timestamptz NOT NULL DEFAULT now(), wer text,
  weg_zug int REFERENCES trains(id) ON DELETE SET NULL, CHECK (num_nonnulls(wagon_id, loco_id) = 1));
CREATE TABLE IF NOT EXISTS plan_fremd(id serial PRIMARY KEY, text text NOT NULL, laenge numeric NOT NULL, lok boolean NOT NULL DEFAULT false);
DO $$ BEGIN   -- fremde Fahrzeuge ohne Stammdaten (nur Freitext und Länge)
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='plan_stand' AND column_name='fremd_id') THEN
    ALTER TABLE plan_stand ADD COLUMN fremd_id int UNIQUE REFERENCES plan_fremd(id) ON DELETE CASCADE;
    ALTER TABLE plan_stand DROP CONSTRAINT IF EXISTS plan_stand_check;
    ALTER TABLE plan_stand ADD CONSTRAINT plan_stand_ein_fzg CHECK (num_nonnulls(wagon_id, loco_id, fremd_id) = 1);
  END IF;
END $$;
CREATE TABLE IF NOT EXISTS gruppen(id serial PRIMARY KEY, name text NOT NULL, updated_by text);   -- fest gekuppelte Fahrzeuge, z. B. Maschinen
CREATE TABLE IF NOT EXISTS gruppen_fz(gruppe_id int NOT NULL REFERENCES gruppen(id) ON DELETE CASCADE, pos int NOT NULL,
  wagon_id int UNIQUE REFERENCES wagons(id) ON DELETE CASCADE, loco_id int UNIQUE REFERENCES locos(id) ON DELETE CASCADE, CHECK (num_nonnulls(wagon_id, loco_id) = 1));
ALTER TABLE wagons ADD COLUMN IF NOT EXISTS farbe int;   -- eigene Farbe im Abstellplan (Nummer aus FARBEN), leer = Standard
ALTER TABLE locos ADD COLUMN IF NOT EXISTS farbe int;
ALTER TABLE plan_fremd ADD COLUMN IF NOT EXISTS farbe int;
ALTER TABLE gruppen ADD COLUMN IF NOT EXISTS farbe int;
CREATE TABLE IF NOT EXISTS plan_farben(id int PRIMARY KEY, text text NOT NULL);   -- Bedeutung der Farben für die Legende
ALTER TABLE plan_stand ADD COLUMN IF NOT EXISTS ort double precision;   -- linke Kante im Gleis, 0 = linkes, 1 = rechtes Ende
CREATE TABLE IF NOT EXISTS plan_gleise(id text PRIMARY KEY, name text NOT NULL, laenge numeric, aktiv boolean NOT NULL);
CREATE TABLE IF NOT EXISTS plan_weichen(id text PRIMARY KEY, name text NOT NULL, lage int, grund int, gesperrt boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS plan_erledigt(fzg text PRIMARY KEY, meldung text NOT NULL);
CREATE TABLE IF NOT EXISTS plan_log(id serial PRIMARY KEY, was text NOT NULL, text text NOT NULL, wer text, am timestamptz NOT NULL DEFAULT now());
"""

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return base64.b64encode(salt).decode() + '$' + base64.b64encode(h).decode()

def check_pw(pw, stored):
    try:
        s, h = stored.split('$'); salt = base64.b64decode(s)
        return hmac.compare_digest(hash_pw(pw, salt), stored)
    except Exception:
        return False

def sign(payload: dict) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    return raw + '.' + hmac.new(SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()

def unsign(tok: str):
    try:
        raw, sig = tok.rsplit('.', 1)
        if not hmac.compare_digest(sig, hmac.new(SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()):
            return None
        p = json.loads(base64.urlsafe_b64decode(raw))
        return p if p.get('exp', 0) > time.time() else None
    except Exception:
        return None

@asynccontextmanager
async def lifespan(app):
    global pool
    pool = ConnectionPool(DB_URL, min_size=1, max_size=8, kwargs=dict(row_factory=dict_row), open=True, timeout=30)
    with pool.connection() as c:
        c.execute(SCHEMA)
        run = plan_sperre(c)
        for r in run('SELECT DISTINCT gleis FROM plan_stand WHERE ort IS NULL'): ort_sichern(c, run, r['gleis'])   # Altbestand bleibt, wo er gezeichnet war
        if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            u = os.environ.get('ADMIN_USER', 'admin'); pw = os.environ.get('ADMIN_PASSWORD', '')
            if not pw:
                raise SystemExit('ADMIN_PASSWORD fehlt (siehe .env.example)')
            c.execute("INSERT INTO users(username,name,pw,role) VALUES(%s,%s,%s,'admin')", (u, u, hash_pw(pw)))
    yield
    pool.close()

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

def q(sql, args=(), one=False, commit=True):
    with pool.connection() as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()

def user(request: Request):
    p = unsign(request.cookies.get('session', ''))
    if not p:
        raise HTTPException(401, 'Nicht angemeldet')
    u = q('SELECT id,username,name,role,active,alle_listen FROM users WHERE id=%s', (p['uid'],), one=True)
    if not u or not u['active']:
        raise HTTPException(401, 'Nicht angemeldet')
    return u

def admin(u=Depends(user)):
    if u['role'] != 'admin':
        raise HTTPException(403, 'Nur Admin')
    return u

ROLES = ('admin', 'user', 'dispo', 'wagenmeister')

def writer(u=Depends(user)):
    if u['role'] == 'dispo':
        raise HTTPException(403, 'Die Rolle Dispo darf hier nur lesen')
    return u

def dispo(u=Depends(user)):
    if u['role'] not in ('admin', 'dispo'):
        raise HTTPException(403, 'Nur Dispo oder Admin')
    return u

def wagenmeister(u=Depends(user)):
    if u['role'] not in ('admin', 'wagenmeister'):
        raise HTTPException(403, 'Nur Wagenmeister oder Admin')
    return u

def abstellen(u=Depends(user)):
    if u['role'] not in ('admin', 'dispo', 'wagenmeister'):
        raise HTTPException(403, 'Nur Dispo, Wagenmeister oder Admin')
    return u

# ---------- Auth ----------
class Login(BaseModel):
    username: str; password: str

_fails, _fails_lock = {}, threading.Lock()   # Adresse -> Zeitpunkte der Fehlversuche

def client_ip(request: Request) -> str:
    """Adresse des Aufrufers für die Login-Sperre.
    X-Real-IP setzt der nginx-Proxy selbst. Der erste Eintrag in X-Forwarded-For (= request.client bei uvicorn
    mit --forwarded-allow-ips "*") kommt dagegen vom Aufrufer; verlässlich ist dort nur der letzte."""
    h = request.headers
    for v in (h.get('x-real-ip'), h.get('x-forwarded-for', '').split(',')[-1], request.client.host if request.client else ''):
        try: a = ipaddress.ip_address((v or '').strip())
        except ValueError: continue
        # IPv6: ein Anschluss hat ein ganzes /64-Netz, daher das Netz sperren
        return str(ipaddress.ip_network((a, 64), strict=False)) if a.version == 6 else str(a)
    return '?'

@app.post('/api/login')
def login(b: Login, response: Response, request: Request):
    ip, now = client_ip(request), time.time()
    with _fails_lock:   # Versuch vorab zählen, damit parallele Anfragen die Grenze nicht umgehen
        for k in list(_fails):
            _fails[k] = [t for t in _fails[k] if t > now - 300]
            if not _fails[k]: del _fails[k]
        if len(_fails.get(ip, [])) >= 10:
            raise HTTPException(429, 'Zu viele Versuche, bitte 5 Minuten warten')
        _fails.setdefault(ip, []).append(now)
    u = q('SELECT * FROM users WHERE lower(username)=lower(%s)', (b.username,), one=True)
    if not u or not u['active'] or not check_pw(b.password, u['pw']):
        raise HTTPException(401, 'Benutzername oder Passwort falsch')
    with _fails_lock:   # erfolgreicher Versuch zählt nicht
        if now in _fails.get(ip, []): _fails[ip].remove(now)
    response.set_cookie('session', sign(dict(uid=u['id'], exp=time.time() + 30 * 86400)), max_age=30 * 86400,
                        httponly=True, samesite='lax', secure=COOKIE_SECURE)
    return dict(id=u['id'], username=u['username'], name=u['name'], role=u['role'], alle_listen=u['alle_listen'])

@app.post('/api/logout')
def logout(response: Response):
    response.delete_cookie('session'); return {}

@app.get('/api/me')
def me(u=Depends(user)):
    return u

class PwChange(BaseModel):
    old: str; new: str

@app.post('/api/me/password')
def change_pw(b: PwChange, u=Depends(user)):
    row = q('SELECT pw FROM users WHERE id=%s', (u['id'],), one=True)
    if not check_pw(b.old, row['pw']):
        raise HTTPException(400, 'Altes Passwort falsch')
    if len(b.new) < 8:
        raise HTTPException(400, 'Neues Passwort: mindestens 8 Zeichen')
    q('UPDATE users SET pw=%s WHERE id=%s', (hash_pw(b.new), u['id'])); return {}

class NameChange(BaseModel):
    name: str

@app.put('/api/me')
def change_name(b: NameChange, u=Depends(user)):
    if not b.name.strip(): raise HTTPException(400, 'Name fehlt')
    q('UPDATE users SET name=%s WHERE id=%s', (b.name.strip(), u['id'])); return {}

class NewUser(BaseModel):
    username: str; name: str; password: str; role: str = 'user'; alle_listen: bool = False

@app.get('/api/users')
def users(a=Depends(admin)):
    return q('SELECT id,username,name,role,active,alle_listen FROM users ORDER BY username')

@app.post('/api/users')
def new_user(b: NewUser, a=Depends(admin)):
    if len(b.password) < 8: raise HTTPException(400, 'Passwort: mindestens 8 Zeichen')
    if b.role not in ROLES: raise HTTPException(400, 'Rolle ungültig')
    try:
        return q('INSERT INTO users(username,name,pw,role,alle_listen) VALUES(%s,%s,%s,%s,%s) RETURNING id', (b.username.strip(), b.name.strip(), hash_pw(b.password), b.role, b.alle_listen), one=True)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, 'Benutzername existiert schon')

class UserPatch(BaseModel):
    name: Optional[str] = None; role: Optional[str] = None; active: Optional[bool] = None; alle_listen: Optional[bool] = None; password: Optional[str] = None

@app.put('/api/users/{uid}')
def patch_user(uid: int, b: UserPatch, a=Depends(admin)):
    if uid == a['id'] and (b.active is False or (b.role and b.role != 'admin')):
        raise HTTPException(400, 'Eigenes Konto nicht sperren/herabstufen')
    if b.role is not None and b.role not in ROLES: raise HTTPException(400, 'Rolle ungültig')
    if b.name is not None: q('UPDATE users SET name=%s WHERE id=%s', (b.name, uid))
    if b.role: q('UPDATE users SET role=%s WHERE id=%s', (b.role, uid))
    if b.active is not None: q('UPDATE users SET active=%s WHERE id=%s', (b.active, uid))
    if b.alle_listen is not None: q('UPDATE users SET alle_listen=%s WHERE id=%s', (b.alle_listen, uid))
    if b.password:
        if len(b.password) < 8: raise HTTPException(400, 'Passwort: mindestens 8 Zeichen')
        q('UPDATE users SET pw=%s WHERE id=%s', (hash_pw(b.password), uid))
    return {}

# ---------- Wagen ----------
class Wagon(BaseModel):
    nummer: str; gattung: Optional[str] = ''; achsen: int; laenge: float; eigengewicht: float
    bremsart: str = 'fest'; bw_fest: Optional[float] = None; bw_leer: Optional[float] = None; bw_beladen: Optional[float] = None
    bw_max: Optional[float] = None; umstellgewicht: Optional[float] = None; sohle: Optional[str] = ''; scheibe: bool = False
    hb_kn: Optional[float] = None; hb_boden: bool = False; hb_art: Optional[str] = None; vmax: Optional[int] = None; einloesig: bool = False; bemerkung: Optional[str] = ''

WCOLS = ['nummer', 'gattung', 'achsen', 'laenge', 'eigengewicht', 'bremsart', 'bw_fest', 'bw_leer', 'bw_beladen', 'bw_max', 'umstellgewicht',
         'sohle', 'scheibe', 'hb_kn', 'hb_boden', 'hb_art', 'vmax', 'einloesig', 'bemerkung']

def clean_num(n):
    d = calc.digits(n)
    if len(d) != 12:
        raise HTTPException(400, 'Wagennummer muss 12 Ziffern haben')
    if not calc.check_ok(d):
        raise HTTPException(400, 'Wagennummer ungültig (Selbstkontrollziffer stimmt nicht)')
    return d

def check_wagon(b: Wagon):
    if b.bremsart not in ('fest', 'lastwechsel', 'automatisch'): raise HTTPException(400, 'Bremsart ungültig')
    if b.bremsart == 'fest' and b.bw_fest is None: raise HTTPException(400, 'Bremsgewicht fehlt')
    if b.bremsart == 'lastwechsel' and (b.bw_leer is None or b.bw_beladen is None or b.umstellgewicht is None):
        raise HTTPException(400, 'Lastwechsel: Bremsgewicht leer, beladen und Umstellgewicht angeben')
    if b.bremsart == 'automatisch' and b.bw_max is None: raise HTTPException(400, 'Maximales Bremsgewicht fehlt')
    if b.sohle not in ('', None, 'LL', 'K', 'GG'): raise HTTPException(400, 'Bremssohle ungültig')
    if b.hb_art is None: b.hb_art = 'boden' if b.hb_boden else ('buehne' if b.hb_kn else '')
    if b.hb_art not in ('', 'boden', 'buehne'): raise HTTPException(400, 'Handbremse ungültig')
    b.hb_boden = b.hb_art == 'boden'
    if not b.hb_art: b.hb_kn = None   # keine Handbremse -> keine Festhaltekraft

WSEL = """SELECT w.*, (SELECT count(*) FROM damages d WHERE d.wagon_id=w.id AND d.status='offen')::int AS offene_schaeden FROM wagons w"""

WSEARCH = ' WHERE nummer LIKE %s OR gattung ILIKE %s'

def wsearch_args(search):
    return ('%' + (calc.digits(search) or search) + '%', '%' + search + '%')

@app.get('/api/wagons')
def wagons(search: str = '', ids: Optional[str] = None, u=Depends(user)):
    if ids is not None:   # gezielt nach IDs (Zugansicht), ohne Obergrenze
        try: wanted = [int(x) for x in ids.split(',') if x.strip()]
        except ValueError: raise HTTPException(400, 'ids ungültig')
        return q(WSEL + ' WHERE w.id = ANY(%s::bigint[]) ORDER BY nummer', (wanted,))
    if search:
        return q(WSEL + WSEARCH + ' ORDER BY nummer LIMIT 500', wsearch_args(search))
    return q(WSEL + ' ORDER BY nummer LIMIT 2000')

@app.get('/api/wagons/count')
def wagons_count(search: str = '', u=Depends(user)):
    if search:
        return q('SELECT count(*)::int AS n FROM wagons w' + WSEARCH, wsearch_args(search), one=True)
    return q('SELECT count(*)::int AS n FROM wagons', one=True)

@app.get('/api/wagons/{wid}')
def wagon(wid: int, u=Depends(user)):
    w = q(WSEL + ' WHERE w.id=%s', (wid,), one=True)
    if not w: raise HTTPException(404, 'Nicht gefunden')
    return w

@app.post('/api/wagons')
def wagon_new(b: Wagon, u=Depends(user)):
    check_wagon(b); b.nummer = clean_num(b.nummer)
    vals = [getattr(b, c) for c in WCOLS]
    try:
        return q(f"INSERT INTO wagons({','.join(WCOLS)},updated_by) VALUES({','.join(['%s'] * (len(WCOLS) + 1))}) RETURNING id", vals + [u['name']], one=True)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, 'Wagen existiert schon')

@app.put('/api/wagons/{wid}')
def wagon_put(wid: int, b: Wagon, u=Depends(writer)):
    check_wagon(b); b.nummer = clean_num(b.nummer)
    try:
        q(f"UPDATE wagons SET {','.join(c + '=%s' for c in WCOLS)},updated_by=%s,updated_at=now() WHERE id=%s", [getattr(b, c) for c in WCOLS] + [u['name'], wid])
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, 'Wagennummer existiert schon')
    return {}

@app.delete('/api/wagons/{wid}')
def wagon_del(wid: int, a=Depends(admin)):
    q('DELETE FROM wagons WHERE id=%s', (wid,)); return {}

# ---------- CSV Import/Export der Wagen (nur Admin) ----------
@app.get('/api/admin/wagons.csv')
def wagons_csv(a=Depends(admin)):
    rows = q('SELECT * FROM wagons ORDER BY nummer')
    return RawResponse(wagon_csv.to_csv(rows).encode('utf-8'), media_type='text/csv; charset=utf-8',
                       headers={'Content-Disposition': 'attachment; filename="wagen.csv"'})

def _same(a, b):
    if a in (None, '') and b in (None, ''): return True
    try: return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError): return a == b

def evaluate(rows):
    """rows: Liste von dict {db-Spalte: Text, optional '_id'}. Liefert pro Zeile Status + (bei gültigen) finale Werte."""
    existing = list(q('SELECT * FROM wagons'))
    by_nr = {r['nummer']: r for r in existing}; by_id = {r['id']: r for r in existing}
    seen, out = set(), []
    for i, rec in enumerate(rows):
        item = {'status': 'fehler', 'nummer': str(rec.get('nummer', '')).strip(), 'aenderungen': [], 'geaendert': [], 'fehler': '', 'final': None, 'old_id': None}
        try:
            nr = calc.digits(rec.get('nummer', ''))
            if len(nr) != 12 or not calc.check_ok(nr):
                raise ValueError('Wagennummer ungültig (12 Ziffern mit korrekter Prüfziffer)')
            item['nummer'] = calc.fmt_n(nr)
            if nr in seen: raise ValueError('Wagennummer kommt mehrfach vor')
            seen.add(nr)
            old = by_id.get(rec.get('_id')) if rec.get('_id') else None
            if old is None: old = by_nr.get(nr)
            elif nr != old['nummer'] and nr in by_nr:
                raise ValueError('Wagennummer existiert schon bei einem anderen Wagen')
            vals = {}
            for name, db, t in wagon_csv.COLS:
                if db == 'nummer': continue
                try: vals[db] = wagon_csv.convert(db, t, str(rec.get(db, '') if rec.get(db) is not None else ''))
                except ValueError as e: raise ValueError(f'{name}: {e}')
            vals['nummer'] = nr
            for k in wagon_csv.REQUIRED:
                if vals.get(k) in (None, ''): raise ValueError(f'Pflichtfeld fehlt: {k}')
            vals.setdefault('hb_boden', False)
            try:
                w = Wagon(**{k: v for k, v in vals.items() if k in Wagon.model_fields})
            except Exception as e:
                er = e.errors()[0] if hasattr(e, 'errors') else {}
                raise ValueError(f"Ungültiger Wert in {'.'.join(map(str, er.get('loc', ())))}: {er.get('msg', e)}")
            try: check_wagon(w)
            except HTTPException as e: raise ValueError(e.detail)
            final = {c: getattr(w, c) for c in WCOLS}
            item['final'] = final
            if old:
                item['old_id'] = old['id']
                names = {db: n for n, db, _ in wagon_csv.COLS}
                ch = [c for c in WCOLS if c != 'hb_boden' and not _same(calc.hb_art(old) if c == 'hb_art' else old.get(c), final[c])]
                item['geaendert'] = ch
                item['aenderungen'] = [f"{names.get(c, c)}: {(calc.hb_art(old) if c == 'hb_art' else old.get(c)) if (calc.hb_art(old) if c == 'hb_art' else old.get(c)) not in (None, '') else '–'} → {final[c] if final[c] not in (None, '') else '–'}" for c in ch]
                item['status'] = 'geändert' if ch else 'unverändert'
            else:
                item['status'] = 'neu'
        except ValueError as e:
            item['fehler'] = str(e)
        out.append(item)
    return out

def _public(it):
    return {k: v for k, v in it.items() if k not in ('final',)}

class RowsBody(BaseModel):
    rows: list[dict]

class CsvBody(BaseModel):
    csv: str

@app.get('/api/admin/wagons/table')
def wagons_table(a=Depends(admin)):
    rows = []
    for r in q('SELECT * FROM wagons ORDER BY nummer'):
        rec = wagon_csv.to_rec(r); rec['_id'] = r['id']; rows.append(rec)
    return {'rows': rows, 'spalten': wagon_csv.spalten()}

@app.post('/api/admin/wagons/parse')
def wagons_parse(b: CsvBody, a=Depends(admin)):
    try:
        heads, rows = wagon_csv.read_table(b.csv)
    except ValueError as e:
        raise HTTPException(400, str(e))
    idx, ignored = {}, []
    for i, h in enumerate(heads):
        m = wagon_csv.BY_NAME.get(h.lower())
        if m: idx[m[0]] = i
        else:
            if h: ignored.append(h)
    if 'nummer' not in idx:
        raise HTTPException(400, 'Spalte „Wagennummer" fehlt')
    by_nr = {r['nummer']: r for r in q('SELECT * FROM wagons')}
    out = []
    for row in rows:
        cell = lambda db: row[idx[db]].strip() if db in idx and idx[db] < len(row) else None
        nr = calc.digits(cell('nummer') or '')
        base = wagon_csv.to_rec(by_nr[nr]) if nr in by_nr else {db: '' for _, db, _ in wagon_csv.COLS}
        if nr not in by_nr:
            base.update(gattung='', scheibe='nein', einloesig='nein', sohle='', hb_art='')
        for _, db, _ in wagon_csv.COLS:
            v = cell(db)
            if v is not None: base[db] = v
        out.append(base)
    return {'rows': out, 'spalten': wagon_csv.spalten(), 'ignorierte_spalten': ignored}

@app.post('/api/admin/wagons/check')
def wagons_check(b: RowsBody, a=Depends(admin)):
    return {'zeilen': [_public(x) for x in evaluate(b.rows)]}

@app.post('/api/admin/wagons/apply')
def wagons_apply(b: RowsBody, a=Depends(admin)):
    ev = evaluate(b.rows)
    bad = [x for x in ev if x['status'] == 'fehler']
    if bad:
        raise HTTPException(400, f"{len(bad)} Zeile(n) mit Fehlern – nichts übernommen")
    n = 0
    try:
        with pool.connection() as c:
            for x in ev:
                if x['status'] not in ('neu', 'geändert'): continue
                f = x['final']; who = a['name'] + ' (Tabelle)'
                if x['status'] == 'neu':
                    c.execute(f"INSERT INTO wagons({','.join(WCOLS)},updated_by) VALUES({','.join(['%s'] * (len(WCOLS) + 1))})", [f[k] for k in WCOLS] + [who])
                else:
                    c.execute(f"UPDATE wagons SET {','.join(k + '=%s' for k in WCOLS)},updated_by=%s,updated_at=now() WHERE id=%s", [f[k] for k in WCOLS] + [who, x['old_id']])
                n += 1
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, 'Wagennummer existiert schon')
    return {'uebernommen': n}

# ---------- Loks ----------
class Loco(BaseModel):
    nummer: str; gewicht: float; achsen: Optional[int] = None; laenge: Optional[float] = None; bw: dict = {}
    hb_kn: Optional[float] = None; hb_boden: bool = False; hb_art: Optional[str] = None; bemerkung: Optional[str] = ''; name: Optional[str] = ''

def loco_hb(b):
    if b.hb_art is None: b.hb_art = 'hand' if b.hb_kn else ''
    if b.hb_art not in ('', 'hand', 'feststell'): raise HTTPException(400, 'Bremse der Lok ungültig')
    if b.hb_art != 'hand': b.hb_kn = None   # Feststellbremse der Lok wird nie angerechnet
    b.hb_boden = False                       # Handbremse der Lok ist immer bühnenbedient

def loco_num(n):
    d = calc.digits(n)
    if len(d) != 12 or not calc.check_ok(d):
        raise HTTPException(400, 'Fahrzeugnummer ungültig (12 Ziffern, Selbstkontrollziffer)')
    return d

@app.get('/api/locos')
def locos(u=Depends(user)):
    return q('SELECT * FROM locos ORDER BY nummer')

@app.post('/api/locos')
def loco_new(b: Loco, u=Depends(user)):
    n = loco_num(b.nummer); loco_hb(b)
    try:
        return q('INSERT INTO locos(nummer,gewicht,achsen,laenge,bw,hb_kn,hb_boden,hb_art,bemerkung,name,updated_by) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id',
                 (n, b.gewicht, b.achsen, b.laenge, Jsonb(b.bw), b.hb_kn, b.hb_boden, b.hb_art, b.bemerkung, (b.name or '').strip(), u['name']), one=True)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, 'Lok existiert schon')

@app.put('/api/locos/{lid}')
def loco_put(lid: int, b: Loco, u=Depends(writer)):
    n = loco_num(b.nummer); loco_hb(b)
    q('UPDATE locos SET nummer=%s,gewicht=%s,achsen=%s,laenge=%s,bw=%s,hb_kn=%s,hb_boden=%s,hb_art=%s,bemerkung=%s,name=%s,updated_by=%s,updated_at=now() WHERE id=%s',
      (n, b.gewicht, b.achsen, b.laenge, Jsonb(b.bw), b.hb_kn, b.hb_boden, b.hb_art, b.bemerkung, (b.name or '').strip(), u['name'], lid)); return {}

@app.delete('/api/locos/{lid}')
def loco_del(lid: int, a=Depends(admin)):
    q('DELETE FROM locos WHERE id=%s', (lid,)); return {}

# ---------- Feste Gruppen (z. B. Maschinen aus mehreren Wagen) ----------
class Gruppe(BaseModel):
    name: str; fahrzeuge: list[str]

def gruppen_lesen(run):
    gs = {g['id']: dict(id=g['id'], name=g['name'], fz=[]) for g in run('SELECT id,name FROM gruppen ORDER BY lower(name),id')}
    for r in run("""SELECT f.gruppe_id, COALESCE('w'||f.wagon_id,'l'||f.loco_id) AS key, COALESCE(f.wagon_id,f.loco_id) AS id, l.id IS NOT NULL AS lok, COALESCE(w.nummer,l.nummer) AS nummer,
                      CASE WHEN l.id IS NOT NULL THEN COALESCE(NULLIF(l.name,''),'Lok') ELSE w.gattung END AS gattung, COALESCE(w.laenge,l.laenge) AS laenge,
                      COALESCE(w.eigengewicht,l.gewicht) AS gewicht, (SELECT count(*)::int FROM damages d WHERE d.wagon_id=w.id AND d.status='offen') AS schaeden
                    FROM gruppen_fz f LEFT JOIN wagons w ON w.id=f.wagon_id LEFT JOIN locos l ON l.id=f.loco_id ORDER BY f.gruppe_id,f.pos"""):
        gs[r.pop('gruppe_id')]['fz'].append(r)
    return list(gs.values())

def gruppe_speichern(b, u, gid=None):
    n, ks = ' '.join(b.name.split()), list(dict.fromkeys(b.fahrzeuge))
    if not n or len(n) > 60: raise HTTPException(400, 'Name: 1 bis 60 Zeichen')
    if any(not re.fullmatch(r'[wl][0-9]{1,9}', k) for k in ks): raise HTTPException(400, 'Fahrzeuge ungültig')
    if not 2 <= len(ks) <= 50: raise HTTPException(400, 'Eine Gruppe braucht mindestens 2 Fahrzeuge (höchstens 50)')
    with pool.connection() as c:
        run = plan_sperre(c); alle = gruppen_lesen(run)
        if gid and all(g['id'] != gid for g in alle): raise HTTPException(404, 'Gruppe nicht gefunden')
        for g in alle:
            if g['id'] == gid: continue
            if g['name'].lower() == n.lower(): raise HTTPException(409, f'Gruppe {n} gibt es schon')
            for f in g['fz']:
                if f['key'] in ks: raise HTTPException(409, f"{calc.fmt_n(f['nummer'])} gehört schon zur Gruppe {g['name']}")
        ids = lambda a: [int(k[1:]) for k in ks if k[0] == a]
        if len(run('SELECT 1 FROM wagons WHERE id=ANY(%s) UNION ALL SELECT 1 FROM locos WHERE id=ANY(%s)', (ids('w'), ids('l')))) != len(ks): raise HTTPException(404, 'Fahrzeug nicht gefunden')
        if gid: c.execute('UPDATE gruppen SET name=%s,updated_by=%s WHERE id=%s', (n, u['name'], gid)); c.execute('DELETE FROM gruppen_fz WHERE gruppe_id=%s', (gid,))
        else: gid = run('INSERT INTO gruppen(name,updated_by) VALUES(%s,%s) RETURNING id', (n, u['name']))[0]['id']
        for i, k in enumerate(ks): c.execute(f"INSERT INTO gruppen_fz(gruppe_id,pos,{SPALTE[k[0]]}) VALUES(%s,%s,%s)", (gid, i, int(k[1:])))
    return dict(id=gid)

@app.get('/api/gruppen')
def gruppen(u=Depends(user)): return _num(gruppen_lesen(q))

@app.post('/api/gruppen')
def gruppe_neu(b: Gruppe, u=Depends(user)): return gruppe_speichern(b, u)

@app.put('/api/gruppen/{gid}')
def gruppe_put(gid: int, b: Gruppe, u=Depends(writer)): return gruppe_speichern(b, u, gid)

@app.delete('/api/gruppen/{gid}')
def gruppe_weg(gid: int, u=Depends(writer)):
    q('DELETE FROM gruppen WHERE id=%s', (gid,)); return {}

# ---------- Schäden ----------
class Damage(BaseModel):
    text: str; code: Optional[str] = None

@app.get('/api/wagons/{wid}/damages')
def damages(wid: int, u=Depends(user)):
    return q('SELECT * FROM damages WHERE wagon_id=%s ORDER BY (status=\'offen\') DESC, created_at DESC', (wid,))

@app.post('/api/wagons/{wid}/damages')
def damage_new(wid: int, b: Damage, u=Depends(writer)):
    if not b.text.strip(): raise HTTPException(400, 'Text fehlt')
    return q('INSERT INTO damages(wagon_id,text,code,created_by) VALUES(%s,%s,%s,%s) RETURNING id', (wid, b.text.strip(), b.code, u['name']), one=True)

@app.get('/api/damages')
def damages_all(status: str = 'offen', search: str = '', u=Depends(wagenmeister)):
    if status not in ('offen', 'behoben', 'alle'): raise HTTPException(400, 'Status ungültig')
    where, args = ['true'], []
    if status != 'alle': where.append('d.status=%s'); args.append(status)
    s = search.strip()
    if s:
        d = calc.digits(s); nr = d if d and not any(ch.isalpha() or ch == '.' for ch in s) else s
        where.append('(w.nummer LIKE %s OR w.gattung ILIKE %s OR d.text ILIKE %s OR d.code ILIKE %s OR d.created_by ILIKE %s)')
        args += ['%' + nr + '%', *['%' + s + '%'] * 3, '%' + s + '%']
    frm = ' FROM damages d JOIN wagons w ON w.id=d.wagon_id WHERE ' + ' AND '.join(where)
    return dict(total=q('SELECT count(*)::int AS n' + frm, args, one=True)['n'],
                offen=q("SELECT count(*)::int AS n, count(DISTINCT wagon_id)::int AS wagen FROM damages WHERE status='offen'", one=True),
                rows=q("SELECT d.*, w.nummer, w.gattung" + frm + " ORDER BY (d.status='offen') DESC, d.created_at DESC LIMIT 500", args))

class DamageStatus(BaseModel):
    status: str

@app.put('/api/damages/{did}')
def damage_status(did: int, b: DamageStatus, u=Depends(writer)):
    if b.status == 'behoben':
        q("UPDATE damages SET status='behoben',fixed_by=%s,fixed_at=now() WHERE id=%s", (u['name'], did))
    else:
        q("UPDATE damages SET status='offen',fixed_by=NULL,fixed_at=NULL WHERE id=%s", (did,))
    return {}

@app.delete('/api/damages/{did}')
def damage_del(did: int, a=Depends(admin)):
    q('DELETE FROM damages WHERE id=%s', (did,)); return {}

# ---------- Züge ----------
class Train(BaseModel):
    titel: str; data: dict

def check_data(d):
    """Grundform prüfen, damit ein kaputter Datensatz nicht die Übersicht aller Benutzer stört."""
    for k in ('wagons', 'loks'):
        v = d.get(k, [])
        if not isinstance(v, list) or any(not isinstance(e, dict) or type(e.get('id')) is not int or not 0 < e['id'] < 2**31
                                          or type(e.get('lok', False)) is not bool for e in v):
            raise HTTPException(400, f'Zugdaten ungültig ({k})')

def sees_all(u): return u['role'] in ('admin', 'dispo') or u['alle_listen']
def may_edit(t, u): return u['role'] == 'admin' or (u['role'] != 'dispo' and t['created_by_id'] == u['id'])

TSEL = 'SELECT t.*, cu.name AS ersteller FROM trains t LEFT JOIN users cu ON cu.id=t.created_by_id'

def load_train(tid, u):
    t = q(TSEL + ' WHERE t.id=%s', (tid,), one=True)
    if not t: raise HTTPException(404, 'Nicht gefunden')
    if not sees_all(u) and t['created_by_id'] != u['id']: raise HTTPException(403, 'Keine Berechtigung für diesen Zug')
    return t

def lock_train(c, tid, u, status):
    """Zug für eine Änderung sperren; prüft Berechtigung und erwarteten Status."""
    t = c.execute(TSEL + ' WHERE t.id=%s FOR UPDATE OF t', (tid,)).fetchone()
    if not t: raise HTTPException(404, 'Nicht gefunden')
    if not may_edit(t, u): raise HTTPException(403, 'Nur der Ersteller darf diesen Zug bearbeiten')
    if t['status'] != status:
        raise HTTPException(409, 'Der Zug ist abgeschlossen – zum Ändern erst wieder öffnen' if status == 'offen' else 'Der Zug ist nicht abgeschlossen')
    return t

@app.get('/api/trains')
def trains(zug: str = '', wagen: str = '', von: str = '', bis: str = '', ersteller: Optional[int] = None, status: str = '', u=Depends(user)):
    sicht, args = ('true', []) if sees_all(u) else ('t.created_by_id=%s', [u['id']])
    where = [sicht]; wargs = list(args)
    def f(sql, *a): where.append(sql); wargs.extend(a)
    if zug.strip(): f("t.data->>'zug' ILIKE %s", '%' + zug.strip() + '%')
    if calc.digits(wagen):
        n = '%' + calc.digits(wagen) + '%'   # abgeschlossen: eingefrorene Nummern, sonst aktuelle Stammdaten
        f("""CASE WHEN t.snapshot IS NOT NULL THEN EXISTS (SELECT 1 FROM jsonb_array_elements(t.snapshot->'calc'->'wagons') e WHERE e->>'nummer' LIKE %s)
             ELSE EXISTS (SELECT 1 FROM jsonb_array_elements(COALESCE(t.data->'wagons','[]')) e
               LEFT JOIN wagons w ON w.id=(e->>'id')::int AND NOT COALESCE((e->>'lok')::boolean,false)
               LEFT JOIN locos l ON l.id=(e->>'id')::int AND COALESCE((e->>'lok')::boolean,false)
               WHERE COALESCE(w.nummer,l.nummer) LIKE %s) END""", n, n)
    if von: f("t.data->>'datum' >= %s", von)
    if bis: f("t.data->>'datum' <= %s AND t.data->>'datum' <> ''", bis)
    if ersteller is not None: f('t.created_by_id=%s', ersteller)
    if status: f('t.status=%s', status)
    w = ' WHERE ' + ' AND '.join(where)
    rows = q("""SELECT t.id,t.titel,t.status,t.updated_by,t.updated_at,t.created_by_id,cu.name AS ersteller,t.data->>'datum' AS datum,
                jsonb_array_length(COALESCE(t.data->'wagons','[]')) AS n FROM trains t LEFT JOIN users cu ON cu.id=t.created_by_id""" + w + ' ORDER BY t.updated_at DESC LIMIT 200', wargs)
    for r in rows: r['darf_bearbeiten'] = may_edit(r, u)
    return dict(rows=rows, total=q('SELECT count(*)::int AS n FROM trains t' + w, wargs, one=True)['n'],
                ersteller=q('SELECT DISTINCT cu.id,cu.name FROM trains t JOIN users cu ON cu.id=t.created_by_id WHERE ' + sicht + ' ORDER BY cu.name', args))

@app.get('/api/trains/{tid}')
def train(tid: int, u=Depends(user)):
    t = load_train(tid, u); s = t.pop('snapshot')
    t['stamm'] = dict(wagons=s['wagons'], locos=s['locos']) if s else None   # eingefrorene Stammdaten
    t['darf_bearbeiten'] = may_edit(t, u)
    t['log'] = q('SELECT aktion,wer,am FROM train_log WHERE train_id=%s ORDER BY id', (tid,))
    return t

@app.post('/api/trains')
def train_new(b: Train, u=Depends(writer)):
    check_data(b.data)
    return q('INSERT INTO trains(titel,data,updated_by,created_by_id) VALUES(%s,%s,%s,%s) RETURNING id', (b.titel, Jsonb(b.data), u['name'], u['id']), one=True)

@app.put('/api/trains/{tid}')
def train_put(tid: int, b: Train, u=Depends(writer)):
    check_data(b.data)
    with pool.connection() as c:
        lock_train(c, tid, u, 'offen')
        c.execute('UPDATE trains SET titel=%s,data=%s,updated_by=%s,updated_at=now() WHERE id=%s', (b.titel, Jsonb(b.data), u['name'], tid))
    return {}

@app.post('/api/trains/{tid}/close')
def train_close(tid: int, u=Depends(writer)):
    """Abschließen: Stammdaten und Berechnung einfrieren, spätere Änderungen an Wagen/Loks wirken nicht mehr."""
    with pool.connection() as c:
        t = lock_train(c, tid, u, 'offen')
        ws, ls = load_stamm(t, lambda s, a: c.execute(s, a).fetchall())
        snap = _num(dict(calc=calc_result(t, ws, ls), wagons=list(ws.values()), locos=list(ls.values())))
        c.execute("UPDATE trains SET status='abgeschlossen',snapshot=%s WHERE id=%s", (Jsonb(snap, dumps=lambda o: json.dumps(o, default=str)), tid))
        c.execute("INSERT INTO train_log(train_id,aktion,wer) VALUES(%s,'abgeschlossen',%s)", (tid, u['name']))
        plan_abfahrt(c, t)
    return {}

@app.post('/api/trains/{tid}/reopen')
def train_reopen(tid: int, u=Depends(writer)):
    with pool.connection() as c:
        lock_train(c, tid, u, 'abgeschlossen')
        c.execute("UPDATE trains SET status='offen',snapshot=NULL WHERE id=%s", (tid,))
        c.execute("INSERT INTO train_log(train_id,aktion,wer) VALUES(%s,'wieder geöffnet',%s)", (tid, u['name']))
        c.execute('UPDATE plan_stand SET weg_zug=NULL WHERE weg_zug=%s', (tid,))
    return {}

@app.post('/api/trains/{tid}/copy')
def train_copy(tid: int, u=Depends(writer)):
    t = load_train(tid, u)
    d = dict(t['data']); d['datum'] = ''; d['vorb'] = {}; d['abst'] = {}
    if t['created_by_id'] != u['id']: d['name'] = u['name']   # fremde Vorlage: eigener Name auf den Vordrucken
    d['wagons'] = [dict(e, abst={}) for e in d.get('wagons', [])]
    return q('INSERT INTO trains(titel,data,updated_by,created_by_id) VALUES(%s,%s,%s,%s) RETURNING id', (t['titel'] + ' (Kopie)', Jsonb(d), u['name'], u['id']), one=True)

@app.delete('/api/trains/{tid}')
def train_del(tid: int, u=Depends(writer)):
    with pool.connection() as c:
        lock_train(c, tid, u, 'offen')
        c.execute('DELETE FROM trains WHERE id=%s', (tid,))
    return {}

def load_stamm(t, run):
    """Wagen und Loks des Zuges aus der Datenbank: ({id: Wagen}, {id: Lok})"""
    e_w = t['data'].get('wagons', [])
    ids = [e['id'] for e in e_w if not e.get('lok')]
    lids = [e['id'] for e in t['data'].get('loks', [])] + [e['id'] for e in e_w if e.get('lok')]
    ws = run(WSEL + ' WHERE w.id = ANY(%s)', (ids,)) if ids else []
    ls = run('SELECT * FROM locos WHERE id = ANY(%s)', (lids,)) if lids else []
    return {w['id']: w for w in ws}, {l['id']: l for l in ls}

def calc_result(t, ws, ls):
    d = calc.build(t['data'], ws, ls, t['data'].get('name') or t['ersteller'] or t['updated_by'] or '')
    d['damage_warn'] = [f"{w['nummer']}: {w['schaden']} offene(r) Schaden" for w in d['wagons'] if w['schaden']]
    return d

def calc_train(t):
    return t['snapshot']['calc'] if t['snapshot'] else calc_result(t, *load_stamm(t, q))

def _num(o):
    import decimal
    if isinstance(o, dict): return {k: _num(v) for k, v in o.items()}
    if isinstance(o, list): return [_num(v) for v in o]
    if isinstance(o, decimal.Decimal): return float(o)
    return o

@app.get('/api/trains/{tid}/calc')
def train_calc(tid: int, u=Depends(user)):
    return _num(calc_train(load_train(tid, u)))

# ---------- Start (Dashboard) und Dispo ----------
def kurz(ts):
    """Kurzfassung mit Berechnung für mehrere Züge; Stammdaten werden gesammelt geladen."""
    offen = [t for t in ts if not t['snapshot']]
    alle = dict(data=dict(wagons=[e for t in offen for e in t['data'].get('wagons', [])], loks=[e for t in offen for e in t['data'].get('loks', [])]))
    ws, ls = load_stamm(alle, q)
    out = []
    for t in ts:
        d = t['data']; k = dict(id=t['id'], titel=t['titel'], status=t['status'], ersteller=t['ersteller'], updated_at=t['updated_at'],
                                zug=d.get('zug') or '', datum=d.get('datum') or '', von=d.get('von') or '', nach=d.get('nach') or '', n=len(d.get('wagons', [])))
        try:
            r = _num(t['snapshot']['calc'] if t['snapshot'] else calc_result(t, ws, ls)); c = r['c']
            k.update(laenge=c['L'] + c['LL'], gewicht=c['GT'], vorh=c['vorh'], minbrh=r['minbrh'], warn=r['warn'] + ['⚠ ' + x for x in r['damage_warn']],
                     wagen=[dict(id=w['id'], lok=w['lok'], nummer=w['nummer']) for w in r['wagons']])
        except Exception:   # ein fehlerhafter Zug darf die Übersicht nicht verhindern
            logging.getLogger('uvicorn.error').exception('Zug %s nicht berechenbar', t['id'])
            k.update(laenge=None, gewicht=None, vorh=None, minbrh=None, warn=['Berechnung nicht möglich, bitte Zug prüfen'], wagen=[])
        out.append(k)
    return out

@app.get('/api/dashboard')
def dashboard(heute: str, u=Depends(user)):
    sicht, a = ('true', []) if sees_all(u) else ('t.created_by_id=%s', [u['id']])
    mein, ma = ('true', []) if u['role'] == 'dispo' else ('t.created_by_id=%s', [u['id']])   # Dispo hat keine eigenen Züge
    PRUEF = 200
    offen = kurz(q(TSEL + f" WHERE {sicht} AND t.status='offen' ORDER BY t.updated_at DESC LIMIT %s", a + [PRUEF]))
    warn = [t for t in offen if t['warn']]
    return dict(
        offen=kurz(q(TSEL + f" WHERE {mein} AND t.status='offen' ORDER BY t.updated_at DESC LIMIT 10", ma)),
        offen_n=q(f"SELECT count(*)::int AS n FROM trains t WHERE {mein} AND t.status='offen'", ma, one=True)['n'],
        heute=kurz(q(TSEL + f" WHERE {sicht} AND t.data->>'datum'=%s ORDER BY t.data->>'zug', t.id", a + [heute])),
        warn=warn[:10], warn_n=len(warn), geprueft=PRUEF if len(offen) == PRUEF else None,
        schaeden=q("""SELECT w.id,w.nummer,w.gattung,count(*)::int AS n,max(d.created_at) AS zuletzt,(array_agg(d.text ORDER BY d.created_at DESC))[1] AS text
                      FROM damages d JOIN wagons w ON w.id=d.wagon_id WHERE d.status='offen' GROUP BY w.id ORDER BY zuletzt DESC LIMIT 10"""),
        schaeden_n=q("SELECT count(DISTINCT wagon_id)::int AS n FROM damages WHERE status='offen'", one=True)['n'])

@app.get('/api/dispo')
def dispo_tag(datum: str, u=Depends(dispo)):
    ts = kurz(q(TSEL + " WHERE t.data->>'datum'=%s ORDER BY t.data->>'zug', t.id", (datum,)))
    vor = {}
    for t in ts:
        for w in t.pop('wagen'):
            e = vor.setdefault((w['lok'], w['id']), dict(nummer=w['nummer'], lok=w['lok'], zuege={}))
            e['zuege'][t['id']] = t['titel']
    return dict(zuege=ts, doppelt=[dict(nummer=e['nummer'], lok=e['lok'], zuege=[dict(id=i, titel=x) for i, x in e['zuege'].items()]) for e in vor.values() if len(e['zuege']) > 1])

# Jeder Einsatz eines Wagens / einer geschleppten Lok in einem datierten Zug. „danach“ lässt Züge vom selben Tag weg,
# wenn beide Abstellungen eine Uhrzeit haben: ort ist die späteste, die andere war also vorher.
EINSATZ = """WITH e AS (
  SELECT t.id AS zug_id, t.titel, t.status, t.data->>'datum' AS datum, COALESCE(t.data->'abst'->>'uhrzeit','') AS uhrzeit,
         btrim(COALESCE(t.data->'abst'->>'bst','')) AS bst, COALESCE(t.data->'abst'->>'gleis','') AS gleis,
         (x->>'id')::int AS wid, COALESCE((x->>'lok')::boolean,false) AS lok
  FROM trains t, jsonb_array_elements(COALESCE(t.data->'wagons','[]')) x WHERE COALESCE(t.data->>'datum','')<>''),
ort AS (SELECT DISTINCT ON (lok,wid) * FROM e WHERE bst<>'' ORDER BY lok,wid,datum DESC,uhrzeit DESC,zug_id DESC),
s AS (SELECT ort.*, COALESCE(w.nummer,l.nummer) AS nummer, CASE WHEN ort.lok THEN 'Lok' ELSE w.gattung END AS gattung
  FROM ort LEFT JOIN wagons w ON w.id=ort.wid AND NOT ort.lok LEFT JOIN locos l ON l.id=ort.wid AND ort.lok
  WHERE COALESCE(w.nummer,l.nummer) IS NOT NULL)
"""

@app.get('/api/dispo/standorte')
def standorte(wagen: str = '', ort: str = '', u=Depends(dispo)):
    where, args = ['true'], []
    if calc.digits(wagen): where.append('nummer LIKE %s'); args.append('%' + calc.digits(wagen) + '%')
    if ort.strip(): where.append('bst ILIKE %s'); args.append('%' + ort.strip() + '%')
    w = ' WHERE ' + ' AND '.join(where)
    return dict(total=q(EINSATZ + 'SELECT count(*)::int AS n FROM s' + w, args, one=True)['n'],
                rows=q(EINSATZ + """SELECT s.*, (SELECT jsonb_agg(jsonb_build_object('id',e.zug_id,'titel',e.titel) ORDER BY e.datum,e.zug_id) FROM e
                         WHERE e.lok=s.lok AND e.wid=s.wid AND e.zug_id<>s.zug_id AND (e.datum>s.datum
                           OR (e.datum=s.datum AND NOT (e.bst<>'' AND e.uhrzeit<>'' AND s.uhrzeit<>'')))) AS danach FROM s""" + w + ' ORDER BY datum DESC,bst,gleis,nummer LIMIT 300', args))

# ---------- Abstellplan Göppingen (ansehen: alle, Fahrzeuge: Dispo/Wagenmeister/Admin, Gleise und Weichen: Dispo/Admin) ----------
GOE = "(COALESCE({0},'') ~* 'g(ö|Ö|oe)ppingen' OR COALESCE({0},'') ~* '^\\s*TGO\\s*$')"   # Betriebsstelle im Meldezettel
HEUTE = "to_char(now() AT TIME ZONE 'Europe/Berlin','YYYY-MM-DD')"
PSEL = """SELECT p.gleis,p.pos,p.ort,p.seit,p.wer,p.weg_zug, COALESCE('w'||p.wagon_id,'l'||p.loco_id,'f'||p.fremd_id) AS key,
  COALESCE(w.nummer,l.nummer,x.text) AS nummer,
  CASE WHEN l.id IS NOT NULL THEN COALESCE(NULLIF(l.name,''),'Lok') WHEN x.id IS NOT NULL THEN CASE WHEN x.lok THEN 'fremde Lok' ELSE 'fremder Wagen' END ELSE w.gattung END AS gattung,
  COALESCE(w.laenge,l.laenge,x.laenge) AS laenge, (l.id IS NOT NULL OR COALESCE(x.lok,false)) AS lok, x.id IS NOT NULL AS fremd, COALESCE(gr.farbe,w.farbe,l.farbe,x.farbe) AS farbe
  FROM plan_stand p LEFT JOIN wagons w ON w.id=p.wagon_id LEFT JOIN locos l ON l.id=p.loco_id LEFT JOIN plan_fremd x ON x.id=p.fremd_id
  LEFT JOIN gruppen_fz gf ON gf.wagon_id=p.wagon_id OR gf.loco_id=p.loco_id LEFT JOIN gruppen gr ON gr.id=gf.gruppe_id"""
FARBEN = ['Grün', 'Hellgrün', 'Türkis', 'Hellblau', 'Lila', 'Pink', 'Gelb', 'Braun']   # Nummer ab 1; Farbwerte in style.css (.c1 bis .c8)

def ort_rechnen(fs, g):
    """Setzt ort und breite (Anteil am Gleis, 0 bis 1) der Fahrzeuge eines Gleises in ihrer Reihenfolge: ohne Überlappung, ohne ort direkt hinter
    dem vorigen. Ohne Nutzlänge zählt die gezeichnete Länge; reicht das Gleis nicht, wird alles lückenlos zusammengeschoben."""
    b = gleisplan.GL[g['id']]; strich = b['x1'] - b['x0']; mass = float(g['laenge'] or strich)
    for f in fs: f['breite'] = max(float(f['laenge'] or 0) / mass, 3 / strich)
    summe = sum(f['breite'] for f in fs)
    if summe >= 1:
        for f in fs: f['breite'] /= summe; f['ort'] = 0
    x = 0
    for f in fs: f['ort'] = max(x, x if f['ort'] is None else f['ort']); x = f['ort'] + f['breite']
    x = 1
    for f in reversed(fs): f['ort'] = max(0, min(f['ort'], x - f['breite'])); x = f['ort']
    return fs

def ort_lesen(run, gleis):
    g = next((g for g in plan_gleise(run) if g['id'] == gleis), None)
    return ort_rechnen(run(PSEL + ' WHERE p.gleis=%s ORDER BY p.pos,p.id', (gleis,)), g) if g else []

def ort_schreiben(c, fs):
    for f in fs: c.execute(f"UPDATE plan_stand SET ort=%s WHERE {SPALTE[f['key'][0]]}=%s", (f['ort'], int(f['key'][1:])))

def ort_sichern(c, run, gleis): ort_schreiben(c, ort_lesen(run, gleis))

SPALTE = dict(w='wagon_id', l='loco_id', f='fremd_id')   # Schlüssel w12 / l3 / f4 -> Spalte in plan_stand

def plan_gleise(run):
    e = {r['id']: r for r in run('SELECT * FROM plan_gleise')}
    return [dict(id=g['id'], **{k: e[g['id']][k] if g['id'] in e else d for k, d in (('name', g['id']), ('laenge', g['laenge']), ('aktiv', g['aktiv']))}) for g in gleisplan.GLEISE]

def plan_weichen(run):
    e = {r['id']: r for r in run('SELECT * FROM plan_weichen')}
    return [dict(id=w['id'], **{k: e[w['id']][k] if w['id'] in e else d for k, d in (('name', w['id']), ('lage', w['lage']), ('grund', w['lage']), ('gesperrt', False))}) for w in gleisplan.WEICHEN]

def prellbock_weg(ws):
    """Weg vom Prellbock (42) nach Westen über die eingetragenen Weichenlagen: ([Weichen], Gleis oder None)"""
    lage, weg, w = {w['id']: w['lage'] for w in ws}, [], gleisplan.PRELLBOCK_AB
    while True:
        weg.append(w)
        if lage[w] is None: return weg, None
        z = gleisplan.WE[w]['schenkel'][lage[w]]['ziel']
        if z[0] == 'G': return weg, z[1:]
        w = z[1:]

def meldungen(run):
    """Fahrzeuge, deren letzte gemeldete Abstellung (bis heute) Göppingen ist und die seither in keinem abgeschlossenen Zug waren."""
    return run("""WITH e AS (
      SELECT t.id AS zug_id, t.titel, t.created_by_id, t.status, t.data->>'datum' AS datum, COALESCE(t.data->'abst'->>'uhrzeit','') AS uhrzeit,
        btrim(COALESCE(t.data->'abst'->>'bst','')) AS bst, btrim(COALESCE(t.data->'abst'->>'gleis','')) AS gleis, x.nr,
        (x.v->>'id')::int AS wid, COALESCE((x.v->>'lok')::boolean,false) AS lok
      FROM trains t, jsonb_array_elements(COALESCE(t.data->'wagons','[]')) WITH ORDINALITY x(v,nr) WHERE COALESCE(t.data->>'datum','')<>''),
    f AS (SELECT *, max(datum) FILTER (WHERE status='abgeschlossen') OVER (PARTITION BY lok,wid) AS zuletzt_weg FROM e WHERE datum<=(SELECT """ + HEUTE + """)),
    ort AS (SELECT DISTINCT ON (lok,wid) * FROM f WHERE bst<>'' ORDER BY lok,wid,datum DESC,uhrzeit DESC,zug_id DESC),
    da AS (SELECT * FROM ort WHERE (zuletzt_weg IS NULL OR zuletzt_weg<=datum) AND """ + GOE.format('bst') + """)
    SELECT CASE WHEN da.lok THEN 'l' ELSE 'w' END||da.wid AS key, concat_ws('|',da.zug_id,da.datum,da.uhrzeit,da.gleis) AS meldung,
      da.zug_id,da.titel,da.created_by_id,da.datum,da.uhrzeit,da.gleis,da.lok,COALESCE(w.nummer,l.nummer) AS nummer,
      CASE WHEN da.lok THEN COALESCE(NULLIF(l.name,''),'Lok') ELSE w.gattung END AS gattung, COALESCE(w.laenge,l.laenge) AS laenge
    FROM da LEFT JOIN wagons w ON w.id=da.wid AND NOT da.lok LEFT JOIN locos l ON l.id=da.wid AND da.lok
    WHERE COALESCE(w.id,l.id) IS NOT NULL
    ORDER BY da.datum DESC,da.uhrzeit DESC,da.zug_id DESC,da.nr""")

def gleis_aus_text(text, gleise):
    """„Gl. 32“ aus dem Meldezettel dem Gleis im Plan zuordnen"""
    n = lambda s: re.sub(r'\s+', '', re.sub(r'^\s*(gleis|gl\.?)\s*', '', s, flags=re.I)).lower()
    return next((g['id'] for g in gleise if n(text) and n(text) in (n(g['id']), n(g['name']))), None)

@app.get('/api/abstellplan')
def abstellplan(u=Depends(user)):
    darf = u['role'] in ('admin', 'dispo'); darf_fz = darf or u['role'] == 'wagenmeister'
    gl, we = plan_gleise(q), plan_weichen(q)
    fz = q(PSEL + ' ORDER BY p.gleis,p.pos,p.id')
    for g in gl: ort_rechnen([f for f in fz if f['gleis'] == g['id']], g)
    sch = {r['wagon_id']: r['n'] for r in q("SELECT wagon_id,count(*)::int AS n FROM damages WHERE status='offen' GROUP BY wagon_id")}
    # offene Züge ab heute (ohne solche, die laut Meldezettel in Göppingen abgestellt wurden) = eingeplant
    plan = {}
    for r in q("""SELECT t.id,t.titel,t.data->>'datum' AS datum,t.created_by_id, CASE WHEN COALESCE((x->>'lok')::boolean,false) THEN 'l' ELSE 'w' END||(x->>'id') AS key
                  FROM trains t, jsonb_array_elements(COALESCE(t.data->'wagons','[]')||CASE WHEN jsonb_typeof(t.data->'loks')='array'
                    THEN (SELECT COALESCE(jsonb_agg(o||'{"lok":true}'),'[]') FROM jsonb_array_elements(t.data->'loks') o) ELSE '[]' END) x
                  WHERE t.status='offen' AND (COALESCE(t.data->>'datum','')='' OR t.data->>'datum'>=""" + HEUTE + ') AND NOT ' + GOE.format("t.data->'abst'->>'bst'") + " ORDER BY NULLIF(t.data->>'datum','') NULLS LAST,t.id"):
        plan.setdefault(r['key'], r)
    weg = {r['id']: r for r in q("SELECT id,titel,data->>'datum' AS datum,created_by_id, COALESCE(data->>'datum','')<=" + HEUTE + ' AS faellig FROM trains WHERE id IN (SELECT weg_zug FROM plan_stand)')}
    def zug(r):   # fremde Züge nur mit Leserecht benennen
        return dict(id=r['id'], titel=r['titel']) if sees_all(u) or r['created_by_id'] == u['id'] else dict(id=None, titel='in einem Zug')
    for f in fz:
        f['schaeden'] = sch.get(int(f['key'][1:]), 0) if f['key'][0] == 'w' else 0
        w = weg.get(f.pop('weg_zug'))
        f['weg'] = zug(w) if w and w['faellig'] else None
        f['eingeplant'] = zug(w) if w and not w['faellig'] else zug(plan[f['key']]) if f['key'] in plan else None
    vor = []
    if darf_fz:
        erl = {r['fzg']: r['meldung'] for r in q('SELECT * FROM plan_erledigt')}; steht = {f['key']: f['gleis'] for f in fz}
        for m in meldungen(q):
            if erl.get(m['key']) == m['meldung']: continue
            m['ziel'] = gleis_aus_text(m['gleis'], gl); m['steht'] = steht.get(m['key'])
            if m['steht'] and m['steht'] == m['ziel']: continue
            m['zug'] = zug(dict(id=m['zug_id'], titel=m.pop('titel'), created_by_id=m.pop('created_by_id'))); vor.append(m)
    wege, ziel = prellbock_weg(we); ft = {r['id']: r['text'] for r in q('SELECT * FROM plan_farben')}
    return _num(dict(farben=[dict(id=i, name=n, text=ft.get(i, '')) for i, n in enumerate(FARBEN, 1)], darf=darf, darf_fz=darf_fz, bild=dict(gleise=gleisplan.GLEISE, weichen=gleisplan.WEICHEN, verbindungen=gleisplan.VERBINDUNGEN, texte=gleisplan.TEXTE),
                     gleise=gl, weichen=we, prellbock=dict(weichen=wege, gleis=ziel), fahrzeuge=fz, vorschlaege=vor, gruppen=[g for g in gruppen_lesen(q) if len(g['fz']) > 1]))

class Fahrzeuge(BaseModel):
    fahrzeuge: list[str]

class Setzen(Fahrzeuge):
    gleis: str; ende: str = 'rechts'

class Reihe(Fahrzeuge):
    gleis: str

class Verschieben(Reihe):
    ort: float = Field(ge=-1, le=2, allow_inf_nan=False)

class Entfernen(Fahrzeuge):
    abgefahren: bool = False

class Farbe(Fahrzeuge):
    farbe: Optional[int] = Field(None, ge=1, le=len(FARBEN))

class FarbTexte(BaseModel):
    texte: list[str] = Field(min_length=len(FARBEN), max_length=len(FARBEN))

class GleisPatch(BaseModel):
    name: str; laenge: Optional[float] = None; aktiv: bool

class WeichePatch(BaseModel):
    name: str; lage: Optional[int] = None; grund: Optional[int] = None; gesperrt: bool = False

def fz_keys(b):
    ks = list(dict.fromkeys(b.fahrzeuge))
    if not ks or len(ks) > 500 or any(not re.fullmatch(r'[wlf][0-9]{1,9}', k) for k in ks): raise HTTPException(400, 'Fahrzeuge ungültig')
    return ks

def plan_sperre(c):
    c.execute('SELECT pg_advisory_xact_lock(7307)')   # Änderungen am Plan nacheinander, damit Reihenfolgen stimmen
    return lambda s, a=(): c.execute(s, a).fetchall()

def plan_log(c, u, was, text):
    c.execute('INSERT INTO plan_log(was,text,wer) VALUES(%s,%s,%s)', (was, text, u['name']))

def nummern(fs): return ', '.join(f['nummer'] if f['key'][0] == 'f' else calc.fmt_n(f['nummer']) for f in fs)

def gruppen_plan(run): return [[f['key'] for f in g['fz']] for g in gruppen_lesen(run) if len(g['fz']) > 1]

def ganze_gruppen(run, ks):
    """Ergänzt feste Gruppen vollständig und in ihrer Reihenfolge. Gedreht bleibt gedreht (laut Auswahl, sonst laut Plan)."""
    von = {k: g for g in gruppen_plan(run) for k in g}; steht = [f['key'] for f in run(PSEL + ' ORDER BY p.gleis,p.pos,p.id')] if von else []; out = []
    for k in ks:
        if k in out: continue
        g = von.get(k, [k]); ist = [x for x in (ks if set(g) <= set(ks) else steht) if x in g]
        out += g[::-1] if len(g) > 1 and ist == g[::-1] else g
    return out

def plan_lage(run, ks):
    da = {f['key']: f for f in run(PSEL)}
    if any(k not in da for k in ks): raise HTTPException(409, 'Der Plan wurde inzwischen geändert – bitte neu laden')
    return [da[k] for k in ks]

def melden_erledigt(c, run, ks):
    for m in meldungen(run):
        if m['key'] in ks: c.execute('INSERT INTO plan_erledigt VALUES(%s,%s) ON CONFLICT(fzg) DO UPDATE SET meldung=excluded.meldung', (m['key'], m['meldung']))

def plan_weg(c, ks):
    for a, sp in SPALTE.items(): c.execute(f'DELETE FROM plan_stand WHERE {sp}=ANY(%s)', ([int(k[1:]) for k in ks if k[0] == a],))

def plan_abfahrt(c, t):
    """Beim Abschließen eines Zuges: seine Fahrzeuge im Plan als vermutlich abgefahren markieren (nicht, wenn er in Göppingen abgestellt wurde
    oder das Fahrzeug erst nach dem Zugdatum in den Plan kam). Die Dispo bestätigt."""
    d = t['data']; e = d.get('wagons', [])
    if c.execute('SELECT ' + GOE.format('%s::text') + ' AS x', ((d.get('abst') or {}).get('bst'),) * 2).fetchone()['x']: return
    plan_sperre(c)
    c.execute("""UPDATE plan_stand SET weg_zug=%s WHERE (wagon_id=ANY(%s) OR loco_id=ANY(%s))
                 AND (%s='' OR to_char(seit AT TIME ZONE 'Europe/Berlin','YYYY-MM-DD')<=%s)""",
              (t['id'], [x['id'] for x in e if not x.get('lok')], [x['id'] for x in e if x.get('lok')] + [x['id'] for x in d.get('loks', [])], d.get('datum') or '', d.get('datum') or ''))

@app.post('/api/abstellplan/setzen')
def plan_setzen(b: Setzen, u=Depends(abstellen)):
    with pool.connection() as c: einstellen(c, plan_sperre(c), u, b)
    return {}

def einstellen(c, run, u, b):
    ks = ganze_gruppen(run, fz_keys(b))
    if b.ende not in ('links', 'rechts'): raise HTTPException(400, 'Ende ungültig')
    g = next((g for g in plan_gleise(run) if g['id'] == b.gleis), None)
    if not g: raise HTTPException(404, 'Gleis unbekannt')
    if not g['aktiv']: raise HTTPException(400, f"Gleis {g['name']} ist nicht zum Abstellen ausgewählt")
    ids = lambda a: [int(k[1:]) for k in ks if k[0] == a]
    fs = {r['key']: r for r in run("SELECT 'w'||id AS key,nummer FROM wagons WHERE id=ANY(%s) UNION ALL SELECT 'l'||id,nummer FROM locos WHERE id=ANY(%s) UNION ALL SELECT 'f'||id,text FROM plan_fremd WHERE id=ANY(%s)", (ids('w'), ids('l'), ids('f')))}
    if len(fs) != len(ks): raise HTTPException(404, 'Fahrzeug nicht gefunden')
    namen = {x['id']: x['name'] for x in plan_gleise(run)}; alt = {f['key']: namen.get(f['gleis'], f['gleis']) for f in run(PSEL)}
    plan_weg(c, ks); da = ort_lesen(run, b.gleis)
    r = run('SELECT COALESCE(min(pos),0) AS a, COALESCE(max(pos),0) AS b FROM plan_stand WHERE gleis=%s', (b.gleis,))[0]
    start = r['a'] - len(ks) if b.ende == 'links' else r['b'] + 1
    for i, k in enumerate(ks):
        c.execute(f"INSERT INTO plan_stand({SPALTE[k[0]]},gleis,pos,wer) VALUES(%s,%s,%s,%s)", (int(k[1:]), b.gleis, start + i, u['name']))
    # Leeres Gleis: ans gewählte Ende. Sonst ohne Lücke an die vorhandenen Fahrzeuge.
    alle = run(PSEL + ' WHERE p.gleis=%s ORDER BY p.pos,p.id', (b.gleis,)); neu = [f for f in alle if f['key'] in ks]
    breit = sum(f['breite'] for f in ort_rechnen([dict(f) for f in neu], g))
    x = (da[0]['ort'] if da else breit) - breit if b.ende == 'links' else da[-1]['ort'] + da[-1]['breite'] if da else 1 - breit
    vorn = {f['key']: f['ort'] for f in da}
    for f in alle: f['ort'] = vorn.get(f['key'])
    if neu: neu[0]['ort'] = x
    ort_schreiben(c, ort_rechnen(alle, g))
    gruppen = {}
    for k in ks: gruppen.setdefault(alt.get(k), []).append(fs[k])
    for von, liste in gruppen.items(): plan_log(c, u, 'Fahrzeug', f"{nummern(liste)}: " + (f"Gleis {von} ans {'linke' if b.ende == 'links' else 'rechte'} Ende" if von == g['name'] else f"{'Gleis ' + von if von else 'neu'} → Gleis {g['name']}"))
    melden_erledigt(c, run, set(ks))

class Fremd(BaseModel):
    text: str; laenge: float; lok: bool = False

class FremdNeu(Fremd):
    gleis: str; ende: str = 'rechts'

def fremd_pruefen(b, run):
    t = ' '.join(b.text.split()); d = calc.digits(t)
    if not t or len(t) > 60: raise HTTPException(400, 'Bezeichnung: 1 bis 60 Zeichen')
    if not 0 < b.laenge <= 1000: raise HTTPException(400, 'Länge ungültig (bis 1000 m)')
    if len(d) == 12 and run('SELECT 1 FROM wagons WHERE nummer=%s UNION ALL SELECT 1 FROM locos WHERE nummer=%s', (d, d)):   # sonst fehlen Schäden und Züge
        raise HTTPException(409, f'{calc.fmt_n(d)} ist schon in der Datenbank – bitte über die Suche auswählen')
    return t

@app.post('/api/abstellplan/fremd')
def plan_fremd_neu(b: FremdNeu, u=Depends(abstellen)):
    """Fremdes Fahrzeug nur mit Freitext und Länge; wird mit dem Herausnehmen aus dem Plan gelöscht."""
    with pool.connection() as c:
        run = plan_sperre(c); t = fremd_pruefen(b, run)
        i = run('INSERT INTO plan_fremd(text,laenge,lok) VALUES(%s,%s,%s) RETURNING id', (t, b.laenge, b.lok))[0]['id']
        einstellen(c, run, u, Setzen(fahrzeuge=[f'f{i}'], gleis=b.gleis, ende=b.ende))
    return dict(key=f'f{i}')

@app.put('/api/abstellplan/fremd/{fid}')
def plan_fremd_put(fid: int, b: Fremd, u=Depends(abstellen)):
    with pool.connection() as c:
        run = plan_sperre(c); alt = run('SELECT * FROM plan_fremd WHERE id=%s', (fid,))
        if not alt: raise HTTPException(409, 'Der Plan wurde inzwischen geändert – bitte neu laden')
        t = fremd_pruefen(b, run); c.execute('UPDATE plan_fremd SET text=%s,laenge=%s,lok=%s WHERE id=%s', (t, b.laenge, b.lok, fid))
        m = lambda x, l: f'{x} ({float(l):g} m)'.replace('.', ',')
        plan_log(c, u, 'Fahrzeug', f"{m(alt[0]['text'], alt[0]['laenge'])} geändert in {m(t, b.laenge)}")
    return {}

@app.post('/api/abstellplan/reihenfolge')
def plan_reihe(b: Reihe, u=Depends(abstellen)):
    ks = fz_keys(b)
    with pool.connection() as c:
        run = plan_sperre(c); da = {f['key']: f for f in run(PSEL + ' WHERE p.gleis=%s', (b.gleis,))}
        if set(da) != set(ks): raise HTTPException(409, 'Das Gleis wurde inzwischen geändert – bitte neu laden')
        vor = ort_lesen(run, b.gleis); alt = [f['key'] for f in vor]
        block = lambda r, g: any(r[i:i + len(g)] in (g, g[::-1]) for i in range(len(r)))
        if any(block(alt, g) and not block(ks, g) for g in gruppen_plan(run)): raise HTTPException(400, 'Eine feste Gruppe muss zusammenbleiben')
        x = vor[0]['ort']; luecken = [n['ort'] - f['ort'] - f['breite'] for f, n in zip(vor, vor[1:])] + [0]
        for i, k in enumerate(ks): c.execute(f"UPDATE plan_stand SET pos=%s WHERE {SPALTE[k[0]]}=%s", (i, int(k[1:])))
        nach = ort_lesen(run, b.gleis)
        for f, l in zip(nach, luecken): f['ort'] = x; x += f['breite'] + l   # Lücken bleiben an ihrem Platz in der Reihe
        ort_schreiben(c, nach)
        plan_log(c, u, 'Fahrzeug', f"Reihenfolge Gleis {next((g['name'] for g in plan_gleise(run) if g['id'] == b.gleis), b.gleis)}: {nummern([da[k] for k in ks])}")
    return {}

@app.post('/api/abstellplan/verschieben')
def plan_verschieben(b: Verschieben, u=Depends(abstellen)):
    """Fahrzeuge im Gleis frei verschieben: ort = neue linke Kante des vordersten. Bis zum nächsten Fahrzeug oder Gleisende, Reihenfolge bleibt."""
    with pool.connection() as c:
        run = plan_sperre(c); fs = ort_lesen(run, b.gleis); ks = fz_keys(b); da = {f['key'] for f in fs}
        ks = set(ks) | (set(ganze_gruppen(run, ks)) & da); mit = [f for f in fs if f['key'] in ks]
        if len(mit) != len(ks): raise HTTPException(409, 'Der Plan wurde inzwischen geändert – bitte neu laden')
        um = b.ort - mit[0]['ort']
        for i, f in enumerate(fs):
            if f['key'] not in ks: continue
            if i == 0 or fs[i - 1]['key'] not in ks: um = max(um, (fs[i - 1]['ort'] + fs[i - 1]['breite'] if i else 0) - f['ort'])
            if i == len(fs) - 1 or fs[i + 1]['key'] not in ks: um = min(um, (fs[i + 1]['ort'] if i < len(fs) - 1 else 1) - f['ort'] - f['breite'])
        if abs(um) < 1e-6: return {}
        for f in mit: f['ort'] += um
        ort_schreiben(c, fs)
        plan_log(c, u, 'Fahrzeug', f"{nummern(mit)}: auf Gleis {next(g['name'] for g in plan_gleise(run) if g['id'] == b.gleis)} nach {'links' if um < 0 else 'rechts'} verschoben")
    return {}

@app.post('/api/abstellplan/entfernen')
def plan_entfernen(b: Entfernen, u=Depends(abstellen)):
    ks = fz_keys(b)
    with pool.connection() as c:
        run = plan_sperre(c); plan_lage(run, ks)
        if not b.abgefahren: da = {f['key'] for f in run(PSEL)}; ks = [k for k in ganze_gruppen(run, ks) if k in da]
        fs = plan_lage(run, ks); namen = {g['id']: g['name'] for g in plan_gleise(run)}
        plan_weg(c, ks); c.execute('DELETE FROM plan_fremd WHERE id=ANY(%s)', ([int(k[1:]) for k in ks if k[0] == 'f'],)); melden_erledigt(c, run, set(ks))
        for g in dict.fromkeys(f['gleis'] for f in fs):
            plan_log(c, u, 'Fahrzeug', f"{nummern([f for f in fs if f['gleis'] == g])}: Gleis {namen.get(g, g)} → {'abgefahren' if b.abgefahren else 'aus dem Plan genommen'}")
    return {}

@app.post('/api/abstellplan/steht-noch')
def plan_steht(b: Fahrzeuge, u=Depends(abstellen)):
    ks = fz_keys(b)
    with pool.connection() as c:
        run = plan_sperre(c); fs = plan_lage(run, ks)
        for k in ks: c.execute(f"UPDATE plan_stand SET weg_zug=NULL WHERE {SPALTE[k[0]]}=%s", (int(k[1:]),))
        plan_log(c, u, 'Fahrzeug', f'{nummern(fs)}: steht noch (nicht abgefahren)')
    return {}

@app.post('/api/abstellplan/vorschlag-ausblenden')
def plan_vorschlag_aus(b: Fahrzeuge, u=Depends(abstellen)):
    ks = fz_keys(b)
    with pool.connection() as c: melden_erledigt(c, plan_sperre(c), set(ks))
    return {}

def plan_name(name, id, alle):
    n = name.strip()
    if not n or len(n) > 20: raise HTTPException(400, 'Bezeichnung: 1 bis 20 Zeichen')
    if any(n.lower() in (x['name'].lower(), x['id'].lower()) for x in alle if x['id'] != id): raise HTTPException(400, 'Bezeichnung ist schon vergeben')
    return n

@app.post('/api/abstellplan/farbe')
def plan_farbe(b: Farbe, u=Depends(dispo)):
    """Farbe der Fahrzeuge setzen (None = Standard). Mitglieder einer festen Gruppe: Farbe gilt für die ganze Gruppe."""
    ks = fz_keys(b); ids = {a: [int(k[1:]) for k in ks if k[0] == a] for a in 'wlf'}
    with pool.connection() as c:
        run = plan_sperre(c); fs = {}
        for a, t, n in (('w', 'wagons', 'nummer'), ('l', 'locos', 'nummer'), ('f', 'plan_fremd', 'text')):
            for r in run(f'UPDATE {t} SET farbe=%s WHERE id=ANY(%s) RETURNING id,{n} AS nummer', (b.farbe, ids[a])): fs[f"{a}{r['id']}"] = dict(key=a, nummer=r['nummer'])
        if len(fs) != len(ks): raise HTTPException(409, 'Der Plan wurde inzwischen geändert – bitte neu laden')
        gs = run('UPDATE gruppen SET farbe=%s WHERE id IN (SELECT gruppe_id FROM gruppen_fz WHERE wagon_id=ANY(%s) OR loco_id=ANY(%s)) RETURNING id,name', (b.farbe, ids['w'], ids['l']))
        for t, sp in (('wagons', 'wagon_id'), ('locos', 'loco_id')):   # in Gruppen zählt nur die Gruppenfarbe
            for r in run(f'UPDATE {t} t SET farbe=NULL FROM gruppen_fz g WHERE g.{sp}=t.id AND g.gruppe_id=ANY(%s) RETURNING t.id', ([g['id'] for g in gs],)): fs.pop(f"{t[0]}{r['id']}", None)
        wer = ', '.join([f"Gruppe {g['name']}" for g in gs] + ([nummern([fs[k] for k in ks if k in fs])] if fs else []))
        plan_log(c, u, 'Farbe', f"{wer}: {FARBEN[b.farbe - 1] if b.farbe else 'Standardfarbe'}")
    return {}

@app.put('/api/abstellplan/farben')
def plan_farbtexte(b: FarbTexte, u=Depends(dispo)):
    ts = [' '.join(t.split()) for t in b.texte]
    if any(len(t) > 40 for t in ts): raise HTTPException(400, 'Bedeutung: höchstens 40 Zeichen')
    with pool.connection() as c:
        run = plan_sperre(c); alt = {r['id']: r['text'] for r in run('SELECT * FROM plan_farben')}
        neu = [(i, t) for i, t in enumerate(ts, 1) if t != alt.get(i, '')]
        for i, t in neu: c.execute('INSERT INTO plan_farben VALUES(%s,%s) ON CONFLICT(id) DO UPDATE SET text=excluded.text', (i, t))
        if neu: plan_log(c, u, 'Farbe', 'Bedeutung: ' + ', '.join(f"{FARBEN[i - 1]} = {t or 'ohne'}" for i, t in neu))
    return {}

@app.put('/api/abstellplan/gleise/{gid}')
def plan_gleis(gid: str, b: GleisPatch, u=Depends(dispo)):
    if gid not in gleisplan.GL: raise HTTPException(404, 'Gleis unbekannt')
    if b.laenge is not None and not 0 < b.laenge <= 2000: raise HTTPException(400, 'Nutzlänge ungültig (1 bis 2000 m)')
    with pool.connection() as c:
        run = plan_sperre(c); alle = plan_gleise(run); alt = next(g for g in alle if g['id'] == gid); n = plan_name(b.name, gid, alle)
        if not b.aktiv and run('SELECT 1 FROM plan_stand WHERE gleis=%s LIMIT 1', (gid,)): raise HTTPException(400, f"Gleis {alt['name']} ist belegt und kann nicht abgewählt werden")
        c.execute('INSERT INTO plan_gleise VALUES(%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET name=excluded.name,laenge=excluded.laenge,aktiv=excluded.aktiv', (gid, n, b.laenge, b.aktiv))
        m = lambda x: f'{float(x):g} m'.replace('.', ',') if x is not None else 'unbekannt'
        t = ([f'heißt jetzt {n}'] if n != alt['name'] else []) + ([f"Nutzlänge {m(alt['laenge'])} → {m(b.laenge)}"] if m(b.laenge) != m(alt['laenge']) else []) \
            + (['zum Abstellen ausgewählt' if b.aktiv else 'nicht mehr zum Abstellen ausgewählt'] if b.aktiv != alt['aktiv'] else [])
        if t: plan_log(c, u, 'Gleis', f"Gleis {alt['name']}: {', '.join(t)}")
    return {}

@app.put('/api/abstellplan/weichen/{wid}')
def plan_weiche(wid: str, b: WeichePatch, u=Depends(dispo)):
    if wid not in gleisplan.WE: raise HTTPException(404, 'Weiche unbekannt')
    if b.lage not in (None, 0, 1) or b.grund not in (None, 0, 1): raise HTTPException(400, 'Weichenlage ungültig')
    with pool.connection() as c:
        run = plan_sperre(c); alle = plan_weichen(run); alt = next(w for w in alle if w['id'] == wid); n = plan_name(b.name, wid, alle)
        if alt['gesperrt'] and b.gesperrt and b.lage != alt['lage'] and alt['lage'] is not None:
            raise HTTPException(409, f"Weiche {alt['name']} ist als nicht benutzbar eingetragen")
        c.execute('INSERT INTO plan_weichen VALUES(%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET name=excluded.name,lage=excluded.lage,grund=excluded.grund,gesperrt=excluded.gesperrt',
                  (wid, n, b.lage, b.grund, b.gesperrt))
        l = lambda x: 'nicht eingetragen' if x is None else gleisplan.WE[wid]['schenkel'][x]['text']
        t = ([f'heißt jetzt {n}'] if n != alt['name'] else []) + ([f"{l(alt['lage'])} → {l(b.lage)}"] if b.lage != alt['lage'] else []) \
            + ([f'Grundstellung {l(b.grund)}'] if b.grund != alt['grund'] else []) + (['nicht benutzbar' if b.gesperrt else 'wieder benutzbar'] if b.gesperrt != alt['gesperrt'] else [])
        if t: plan_log(c, u, 'Weiche', f"Weiche {alt['name']}: {', '.join(t)}")
    return {}

@app.post('/api/abstellplan/grundstellung')
def plan_grundstellung(u=Depends(dispo)):
    """Alle benutzbaren Weichen mit eingetragener Grundstellung in diese stellen."""
    with pool.connection() as c:
        ws = [w for w in plan_weichen(plan_sperre(c)) if w['grund'] is not None and w['lage'] != w['grund'] and not w['gesperrt']]
        for w in ws:
            c.execute('INSERT INTO plan_weichen VALUES(%s,%s,%s,%s,false) ON CONFLICT(id) DO UPDATE SET lage=excluded.lage', (w['id'], w['name'], w['grund'], w['grund']))
        if ws: plan_log(c, u, 'Weiche', 'Grundstellung hergestellt: Weiche ' + ', '.join(w['name'] for w in ws))
    return dict(n=len(ws))

@app.get('/api/abstellplan/verlauf')
def plan_verlauf(search: str = '', u=Depends(user)):
    s = search.strip(); d = calc.digits(s)
    return q("SELECT * FROM plan_log WHERE text ILIKE %s OR wer ILIKE %s OR (%s<>'' AND regexp_replace(text,'[ -]','','g') LIKE %s) ORDER BY id DESC LIMIT 100",
             ('%' + s + '%', '%' + s + '%', d if len(d) >= 4 else '', '%' + d + '%'))

KINDS = {'wagenliste': 'Wagenliste', 'bremszettel': 'Bremszettel', 'abstellung': 'Meldezettel Abstellung', 'zugvorbereitung': 'Meldezettel Zugvorbereitung'}

@app.get('/api/trains/{tid}/pdf/{kind}')
def train_pdf(tid: int, kind: str, u=Depends(user)):
    t = load_train(tid, u)
    kinds = list(KINDS) if kind == 'alle' else [kind]
    if any(k not in KINDS for k in kinds): raise HTTPException(404, 'Unbekannter Vordruck')
    d = _num(calc_train(t))
    pdf = forms.render(d, kinds)
    fn = f"{'Alle Vordrucke' if kind == 'alle' else KINDS[kind]} Zug {d['zug'] or t['id']}.pdf".replace('/', '-')
    return Response(pdf, media_type='application/pdf', headers={'Content-Disposition': f'inline; filename="{fn}"'})

@app.get('/healthz')
def health():
    return {'ok': True}

# ---------- Frontend ----------
@app.get('/')
def index():
    return FileResponse(os.path.join(FRONT, 'index.html'), headers={'Cache-Control': 'no-cache'})

app.mount('/', StaticFiles(directory=FRONT), name='static')
