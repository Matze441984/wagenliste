"""Berechnungen für Wagenzug / Bremszettel (reine Funktionen, ohne DB)."""
import math

def ru(x):
    return int(x + 0.5)

def check_ok(num: str) -> bool:
    """UIC-Selbstkontrollziffer (12-stellige Fahrzeugnummer)."""
    d = ''.join(ch for ch in str(num) if ch.isdigit())
    if len(d) != 12:
        return False
    s = sum(sum(int(c) for c in str(int(ch) * (2 if i % 2 == 0 else 1))) for i, ch in enumerate(d[:11]))
    return (10 - s % 10) % 10 == int(d[11])

def digits(num):
    return ''.join(ch for ch in str(num) if ch.isdigit())

def split_n(num):
    d = digits(num)
    return [d[0:2], d[2:4], d[4:8], d[8:11], d[11:12]]

def fmt_n(num):
    g = split_n(num)
    return f"{g[0]} {g[1]} {g[2]} {g[3]}-{g[4]}"

def hb_art(w):
    """Handbremse des Wagens: '' (keine), 'boden' oder 'buehne'. Nur ohne Angabe (None) aus den Altfeldern abgeleitet."""
    if w.get('hb_art') is not None:
        return w['hb_art']
    return 'boden' if w.get('hb_boden') else ('buehne' if w.get('hb_kn') else '')

def wagon_brake(w, lad):
    total = float(w['eigengewicht']) + lad
    art = w.get('bremsart') or 'fest'
    if art == 'lastwechsel':
        u = float(w.get('umstellgewicht') or 0)
        return float(w.get('bw_leer') or 0) if u > total else float(w.get('bw_beladen') or 0)
    if art == 'automatisch':
        return min(total, float(w.get('bw_max') or 0))
    return float(w.get('bw_fest') or 0)

def kn(x):
    return f"{float(x):.1f}".replace('.', ',').rstrip('0').rstrip(',') + ' kN'

def build(train, wagons, locos, name):
    """train: JSON aus DB; wagons/locos: dict id->Zeile. Liefert D für forms.render."""
    ws, warn = [], []
    bs = train.get('bremsstellung') or 'P'
    for e in train.get('wagons', []):
        if e.get('lok'):   # Lok im Schlepp: zählt wie ein Wagen
            l = locos.get(e['id'])
            if not l:
                warn.append(f"Lok id {e['id']} nicht mehr in der Datenbank")
                continue
            hand = (l.get('hb_art') or ('hand' if l.get('hb_kn') else '')) == 'hand'
            w = dict(id=l['id'], nummer=l['nummer'], gattung='Lok', achsen=int(l.get('achsen') or 0), laenge=float(l.get('laenge') or 0),
                     eigengewicht=float(l['gewicht']), bremsart='fest', bw_fest=float((l.get('bw') or {}).get(bs) or 0), sohle='', scheibe=False,
                     hb_art='buehne' if hand else '', hb_kn=l.get('hb_kn') if hand else None, einloesig=False, vmax=None, offene_schaeden=0)
        else:
            w = wagons.get(e['id'])
            if not w:
                warn.append(f"Wagen id {e['id']} nicht mehr in der Datenbank")
                continue
        lad = float(e.get('lad') or 0)
        tot = float(w['eigengewicht']) + lad
        bw_std = wagon_brake(w, lad)
        bwo = e.get('bwo')
        ueber = bwo not in (None, '')
        bw = float(bwo) if ueber else bw_std
        sohle = (w.get('sohle') or '') + (', D' if w.get('scheibe') else '')
        bem = [sohle.strip(', ')]
        hart = hb_art(w)
        if hart:
            bem[0] = (bem[0] + ', ' if bem[0] else '') + ('(H)' if hart == 'boden' else 'H')
            if w.get('hb_kn'):
                bem.append(kn(w['hb_kn']))
        rem = (e.get('bem') or '').strip()
        if rem:
            if not bem[0]: bem[0] = rem
            elif len(bem) > 1: bem[1] += ', ' + rem
            else: bem.append(rem)
        aw = dict(e.get('abst') or {})
        if not hart: aw.pop('fest', None)
        if w.get('bremsart') != 'lastwechsel': aw.pop('lw', None)
        if not check_ok(w['nummer']):
            warn.append(f"Wagennummer {w['nummer']} ungültig")
        ws.append(dict(id=w['id'], lok=bool(e.get('lok')), nummer=w['nummer'], n=split_n(w['nummer']), gat=w.get('gattung') or '',
                       ax=int(w['achsen']), l=float(w['laenge']), eig=float(w['eigengewicht']), lad=lad,
                       tot=ru(tot), bw=ru(bw), bw_std=ru(bw_std), bwo=ueber, gebremst=bw > 0, bem=bem, hb=w.get('hb_kn') if hart else None, boden=(hart == 'boden'),
                       sohle=w.get('sohle') or '', scheibe=bool(w.get('scheibe')), einl=bool(w.get('einloesig')),
                       vmax=w.get('vmax'), von=e.get('von') or train.get('von') or '', nach=e.get('nach') or train.get('nach') or '',
                       abst=aw, schaden=w.get('offene_schaeden', 0)))
    ls = []
    for e in train.get('loks', []):
        l = locos.get(e['id'])
        if l:
            bwd = l.get('bw') or {}
            ls.append(dict(nummer=l['nummer'], gew=float(l['gewicht']), ax=int(l.get('achsen') or 0), l=float(l.get('laenge') or 0),
                           bw=float(bwd.get(bs) or 0)))
    T = sum(w['tot'] for w in ws); BW = sum(w['bw'] for w in ws); AX = sum(w['ax'] for w in ws); L = sum(w['l'] for w in ws)
    LT = sum(ru(l['gew']) for l in ls); LBW = sum(ru(l['bw']) for l in ls); LAX = sum(l['ax'] for l in ls); LL = sum(l['l'] for l in ls)
    AXB = sum(w['ax'] for w in ws if w['gebremst'])
    for w in ws:
        if w['bwo']:
            warn.append(f"Wagen {fmt_n(w['nummer'])}: Bremsgewicht im Zug überschrieben auf {w['bw']} t (Stammdaten {w['bw_std']} t)")
    if ws and ws[-1]['bwo'] and not ws[-1]['gebremst']:
        warn.append("Letzter Wagen hat keine wirksame Bremse – nur zulässig, wenn bauartbedingt nicht anders möglich")
    if AXB < math.ceil(AX * 9 / 10):
        warn.append(f"Gebremste Achsen: {AXB}, erforderlich {math.ceil(AX * 9 / 10)}")
    GT, GBW = T + LT, BW + LBW
    vorh = GBW * 100 // GT if GT else 0
    minb = train.get('minbrh')
    fehl = max(0, int(minb) - vorh) if minb not in (None, '') else None
    if fehl:
        warn.append(f"Bremshundertstel fehlen: {fehl} (vorhanden {vorh}, erforderlich {minb})")
    slow = [w['vmax'] for w in ws if w['vmax'] and train.get('vmax') and int(w['vmax']) < int(train['vmax'])]
    ab = train.get('abst') or {}
    vb = train.get('vorb') or {}
    dt = train.get('datum') or ''
    date = '.'.join(reversed(dt.split('-'))) if dt.count('-') == 2 else dt
    gesamt_festhalt = sum(float(w['hb'] or 0) for w in ws)
    return dict(
        date=date, zug=train.get('zug') or '', name=name, von=train.get('von') or '', bs=bs, minbrh=minb, gg=bool(train.get('gefahrgut')),
        wagons=ws, loks=ls, warn=warn, abst=ab, vorb=vb,
        c=dict(T=T, BW=BW, AX=AX, L=L, LT=LT, LBW=LBW, LAX=LAX, LL=LL, GT=GT, GBW=GBW, vorh=vorh, fehl=fehl,
               AXB=AXB, n_einl=sum(1 for w in ws if w['einl'] and w['gebremst']), n_mehr=sum(1 for w in ws if not w['einl'] and w['gebremst']),
               n_D=sum(1 for w in ws if w['scheibe'] and w['gebremst']), n_K=sum(1 for w in ws if w['sohle'] in ('K', 'LL') and w['gebremst']),
               erf_achsen=math.ceil(AX * 9 / 10), slow=min(slow) if slow else None, festhalt=gesamt_festhalt))
