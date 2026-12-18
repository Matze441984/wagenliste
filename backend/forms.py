"""PDF-Vordrucke (reportlab): Wagenliste, Bremszettel, Meldezettel Abstellung, Meldezettel Zugvorbereitung."""
import io, glob, math, threading
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, A5
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import black, HexColor

reg = glob.glob('/usr/share/fonts/truetype/**/LiberationSans-Regular.ttf', recursive=True)
if reg:
    pdfmetrics.registerFont(TTFont('R', reg[0])); pdfmetrics.registerFont(TTFont('B', reg[0].replace('Regular', 'Bold'))); R, B = 'R', 'B'
else:
    R, B = 'Helvetica', 'Helvetica-Bold'
INK = HexColor('#1a3a8f')
LOCK = threading.Lock()
EX = False  # True: roter Hinweis BEISPIELDATEN
W = []; T = BW = AX = 0; L = 0.0; DATE = NAME = ZUG = VON = BS = ''; D = {}; CH = []; LAST = True; PAGE = ''; SHEET = []; V = {}; AB = {}
ru = lambda x: int(x + 0.5)

def bind(d):
    global W, T, BW, AX, L, DATE, NAME, ZUG, VON, BS, D, V, AB
    D = d; W = d['wagons']; c = d['c']; T, BW, AX, L = c['T'], c['BW'], c['AX'], c['L']
    DATE, NAME, ZUG, VON, BS = d['date'], d['name'], d['zug'], d['von'], d['bs']; V = d['vorb']; AB = d['abst']

class P:
    def __init__(s,c,H): s.c,s.H=c,H
    def line(s,x1,y1,x2,y2,w=.5): s.c.setLineWidth(w); s.c.line(x1,s.H-y1,x2,s.H-y2)
    def rect(s,x,y,w,h,lw=.7): s.c.setLineWidth(lw); s.c.rect(x,s.H-y-h,w,h)
    def t(s,x,y,txt,sz=8,f=R,a='l',col=black,maxw=None,rot=0):
        c=s.c; txt=str(txt)
        if maxw:
            while sz>4 and pdfmetrics.stringWidth(txt,f,sz)>maxw: sz-=.25
        c.saveState(); c.setFillColor(col); c.setFont(f,sz); c.translate(x,s.H-y); c.rotate(rot)
        {'l':c.drawString,'c':c.drawCentredString,'r':c.drawRightString}[a](0,0,txt); c.restoreState()
    def v(s,x,y,txt,sz=9,a='c',maxw=None): s.t(x,y,txt,sz,R,a,INK,maxw)
    def box(s,x,y,on=False,sz=7):
        s.rect(x,y,sz,sz,.8)
        if on: s.c.setStrokeColor(INK); s.line(x,y,x+sz,y+sz,1.2); s.line(x+sz,y,x,y+sz,1.2); s.c.setStrokeColor(black)
def mark(p,H,fill):
    if EX: p.t(p.c._pagesize[0]-14,12,'BEISPIELDATEN',7,B,'r',HexColor('#c00000'))

def wagenliste(c,fill):
    c.setPageSize(A4); w,H=A4; p=P(c,H); mark(p,H,fill)
    p.rect(14,20,567,806,1)
    p.t(28,66,'Wagenliste',17,B); p.t(165,66,'Datum',13); p.line(215,68,390,68)
    if fill: p.v(300,64,DATE,11)
    X=[28,260,420,567]
    for y in (78,94,112,130,148,166,184): p.line(28,y,567,y)
    for x in X: p.line(x,78,x,184)
    for x,a in ((144,'a'),(340,'b'),(493,'c')): p.t(x,90,a,9,a='c')
    p.t(144,104,'Zugnummer(n)',9,a='c'); p.t(264,104,'Zugführer',8); p.t(340,108,'Name',8,a='c'); p.t(493,108,'ab Zugnummer/Betriebsstelle',8,a='c')
    if fill: p.v(144,126,ZUG,11); p.v(340,126,NAME,11); p.v(493,126,(ZUG+' / '+VON) if VON else ZUG,10,maxw=140)
    cw=[('1a',17),('1b',17),('1c',33),('1d',23),('1e',11),('2',22),('3a',14),('3b',14),('4',30),('5a',19),('5b',19),('6a',19),('6b',17),('6c',17),('6d',19),('6e',19),('7',64),('8',58),('9',58),('10',49)]
    s=539/sum(a for _,a in cw); x=[28]
    for _,a in cw: x.append(x[-1]+a*s)
    top,sub,body,end=196,209,272,780; rh=(end-body)/30
    p.line(28,top,567,top,1); p.line(28,sub,567,sub)
    for i,xx in enumerate(x):
        p.line(xx,sub+30 if i in (1,2,3,4) else 222 if i in (7,12,13,14,15) else top,xx,end)
    for i,(n,_) in enumerate(cw): p.t((x[i]+x[i+1])/2,205,n,6.5,a='c')
    mid=lambda a,b=None:(x[a]+x[b if b else a+1])/2
    p.t(mid(0,5),233,'Wagennummer',7,a='c')
    for i,l in enumerate(['1+2','3+4','5–8','9–11','12']): p.t(mid(i),267,l,6.5,a='c')
    rt=lambda i,txt,y=268: p.t(mid(i)+2,y,txt,6,rot=90)
    rt(5,'Gattungs-'); p.t(mid(5)+8,268,'buchstaben',6,rot=90)
    p.t(mid(6,8),219,'Achsen',6,a='c'); rt(6,'beladen'); rt(7,'leer')
    for k,l in enumerate(['Länge','über','Puffer']): p.t(mid(8),219+k*8,l,6,a='c')
    p.t(x[8]+3,267,'m',6); p.t(x[9]-3,267,'1/10',5,a='r')
    p.t(mid(9)-1,252,'Gewicht',6,rot=90,a='c') if False else None
    rt(9,'Gew. Ladung',258); rt(10,'Gesamtgew.',258); p.t(mid(9),267,'t',6,a='c'); p.t(mid(10),267,'t',6,a='c')
    p.t(mid(11,16),219,'Bremsgewicht',6.5,a='c'); p.line(x[11],222,x[16],222)
    for i,ls in ((11,['R','+','Mg']),(12,['(R)','','rot']),(13,['R','','weiß']),(14,['P']),(15,['G'])):
        for k,l in enumerate(ls): p.t(mid(i),(245 if len(ls)>1 else 255)+k*11,l,6.5,a='c')
    p.t(mid(16),219,'Sitzplätze',6,a='c'); d=(x[17]-x[16])/3
    for k in (1,2): p.line(x[16]+k*d,222 if k==2 else 240,x[16]+k*d,end)
    p.t(x[16]+d/2,252,'1.',6,a='c'); p.t(x[16]+1.5*d,252,'2.',6,a='c'); p.t(x[16]+2.5*d+2,256,'Ordn.-Nr.',5.5,rot=90)
    p.line(x[16],259,x[17],259); p.t(mid(16),268,'Richt-/Kennzahl',5.5,a='c')
    for i,ls in ((17,['Versand-','bahnhof']),(18,['Bestimmungs-','bahnhof']),(19,['Bemerkungen'])):
        for k,l in enumerate(ls): p.t(mid(i),240+k*9,l,6,a='c',maxw=x[i+1]-x[i]-1)
    for r in range(31): p.line(28,body+r*rh,567,body+r*rh,1 if r%10==0 else .35)
    p.t(28,812,'BRW.4311V01 Wagenliste',7)
    if not fill: return
    bcol=14 if BS=='P' else 15
    def row(r,vals):
        y=body+r*rh+rh*.72
        for i,val in vals.items(): p.v(mid(i),y,val,7,maxw=x[i+1]-x[i]-1.5)
    for r,wg in enumerate(CH):
        m,dz=f"{wg['l']:.1f}".split('.')
        bcol=14 if BS=='P' else 15
        row(r,{0:wg['n'][0],1:wg['n'][1],2:wg['n'][2],3:wg['n'][3],4:wg['n'][4],5:wg['gat'],(6 if wg['lad']>0 else 7):wg['ax'],9:(ru(wg['lad']) if wg['lad']>0 else ''),10:wg['tot'],bcol:wg['bw'],17:wg['von'],18:wg['nach']})
        y=body+r*rh+rh*.72; p.v(x[8]+(x[9]-x[8])*.35,y,m,7); p.v(x[9]-6,y,dz,7)
        bem=[t for t in wg['bem'] if t]
        if len(bem)==1: p.v(mid(19),y,bem[0],7,maxw=x[20]-x[19]-1.5)
        elif len(bem)>1:
            p.v(mid(19),y-4.5,bem[0],6,maxw=x[20]-x[19]-1.5); p.v(mid(19),y+3.5,bem[1],6,maxw=x[20]-x[19]-1.5)
    if LAST:
        r=len(CH)
        p.line(28,body+r*rh,567,body+r*rh,1.4); p.t(x[0]+4,body+r*rh+rh*.72,'Summe',7,B)
        row(r,{7:AX,10:T,bcol:BW}); p.v(x[8]+(x[9]-x[8])*.5,body+r*rh+rh*.72,f'{L:.1f}'.replace('.',','),7)

def bremszettel(c,fill):
    c.setPageSize(A4); w,H=A4; p=P(c,H); mark(p,H,fill)
    p.rect(30,28,535,768,1.5)
    p.t(38,52,'Bremszettel',16,B); p.t(230,52,'Datum',10); p.line(268,54,450,54)
    if fill: p.v(355,50,DATE,11)
    for y in (62,75,90,108,126,144): p.line(30,y,565,y)
    p.line(400,62,400,144); p.t(215,72,'a',8,a='c'); p.t(482,72,'b',8,a='c'); p.t(215,86,'Zugnummer(n)',8,a='c'); p.t(482,86,'ab Betriebsstelle',8,a='c')
    if fill: p.v(215,104,ZUG,11); p.v(482,104,VON,11)
    X=[30,105,140,380,435,500,565]
    p.line(30,156,565,156,1.5)
    for i,n in enumerate('123456'): p.t((X[i]+X[i+1])/2,170,n,8,a='c')
    p.line(30,176,565,176)
    p.t(122,200,'Zeile',8,a='c'); p.t(260,200,'Bezeichnung',8,a='c'); p.t(407,200,'Wagenzug',7.5,a='c'); p.t(532,200,'Gesamtzug',7.5,a='c')
    for k,l in enumerate(['arbeitende','Trieb-','fahrzeuge']): p.t(467,190+k*10,l,7.5,a='c')
    rows=[(1,'Gewicht [t]',19),(2,'Bremsgewicht [t]',19),(3,'Zahl der Achsen',19),(4,'Mindestbremshundertstel',19),(5,'Vorhandene Bremshundertstel',30),(6,'Fehlende Bremshundertstel',19),(7,'Nummer des letzten Fahrzeuges',19),(8,'Zahl der einlösigen Bremsen',17),(9,'Zahl der mehrlösigen Bremsen',17),(10,'Zahl der Bremsen mit (D)',17),(11,'Zahl der Bremsen mit (K), (L) und (LL)',17),(12,'Zahl der Matrossow-Bremsen',17),(13,'Länge [m]',17),(14,'Zahl der gebremsten Achsen',17),(15,'Zahl der erforderlichen gebremsten Achsen',28),(16,'Zulässige Geschwindigkeit ist niedriger als die des Zuges gemäß Fahrplanangaben',36),
      (21,'NBÜ/ep-Bremse an allen Fahrzeugen im Wagenzug vorhanden',26),(22,'Notbremsüberbrückung wirksam',17),(23,'den Kennbuchstaben h, z oder (ee)',17),(24,'den Kennbuchstaben n oder y',17),(25,'„TB 0“',17),(26,'',22),(27,'„o. Zub“',17),(28,'dem Kennbuchstaben a',17),(29,'',22),(31,'Im Wagenzug sind Fahrzeuge mit gefährlichen Gütern',19),(32,'',22)]
    y=212; p.line(30,y,565,y,1); ys={}
    for n,txt,h in rows:
        ys[n]=(y,h); y+=h
        x2=535 if 21<=n<32 else 565
        p.line(236 if n in (23,24,25,27,28) else 105,y,x2,y,.35)
        if n in (23,24,25,27,28): p.line(105,y,140,y,.35); p.line(380,y,x2,y,.35)
    end=y
    y1=lambda n:ys[n][0]; y2=lambda n:ys[n][0]+ys[n][1]; cy=lambda n:y1(n)+ys[n][1]/2+3
    for b in (y1(21),y1(31),end): p.line(30,b,565,b,1.2)
    for xx in (105,140,380): p.line(xx,176,xx,end)
    p.line(435,176,435,end); p.line(500,176,500,y2(16))
    for n,txt,h in rows:
        p.t(122,cy(n),n,8,a='c')
        x0=146
        if 23<=n<=29: x0=242
        if n==5:
            p.t(x0,cy(n),'Vorhandene',8); p.t(x0,cy(n)+10,'Bremshundertstel',8); p.t(315,y1(n)+12,'Zeile 2, Sp. 6 x 100',7,a='c'); p.line(265,y1(n)+15,365,y1(n)+15); p.t(315,y1(n)+25,'Zeile 1, Sp. 6',7,a='c')
        elif n==15:
            p.t(x0,cy(n)-4,'Zahl der erforderlichen',8); p.t(x0,cy(n)+6,'gebremsten Achsen',8); p.t(320,y1(n)+11,'Zeile 3, Sp. 4 x 9',7,a='c'); p.line(275,y1(n)+14,365,y1(n)+14); p.t(320,y1(n)+23,'10',7,a='c')
        elif n in (16,21):
            a,b=txt.split(' als ') if n==16 else txt.split(' im ')
            p.t(x0,y1(n)+12,a+(' als' if n==16 else ' im'),8); p.t(x0,y1(n)+23,b,8)
        else: p.t(x0,cy(n),txt,8)
        if n in (26,29,32): p.line(x0,y2(n)-6,374,y2(n)-6)
    p.line(236,y1(23),236,y2(29))
    for a,b,l in ((23,26,['Im Wagenzug sind','Fahrzeuge mit']),(27,29,['Im Wagenzug sind','ausschließlich','Fahrzeuge mit'])):
        for k,s in enumerate(l): p.t(146,(y1(a)+y2(b))/2-4+k*10,s,8)
    for n,l in ((1,['Angaben für','Reise- und','Güterzüge']),(21,['Angaben für','Reisezüge']),(31,['Angaben für','Güterzüge'])):
        for k,s in enumerate(l): p.t(36,y1(n)+12+k*10,s,8)
    # gekreuzte Felder
    for x0,x1 in ((380,435),(435,500)): p.line(x0,y1(4),x1,y2(5)); p.line(x0,y2(5),x1,y1(4))
    def jn(n,xc,yy,pick):
        p.t(xc,yy,'nein / ja',8,a='c')
        if pick:
            off=-13 if pick=='ja' else 6   # das Nichtzutreffende durchstreichen
            x0=xc-14 if pick=='nein' and False else (xc+4 if pick=='nein' else xc-16)
            p.c.setStrokeColor(INK); p.line(x0,yy+2,x0+12,yy-8,1.1); p.c.setStrokeColor(black)
    for k,xc in enumerate((407,467,532)):
        jn(16,xc,y1(16)+15,(('ja' if D['c']['slow'] else 'nein') if fill and k!=1 else None)); p.t(xc,y1(16)+30,'….... km/h*)',7,a='c')
    for n in (21,22,23,24,25,26,27,28,29,31,32):
        jn(n,407,cy(n),(('ja' if D['gg'] else 'nein') if fill and n==31 else None))
    p.t(560,(y1(21)+end)/2,'Nichtzutreffendes schräg durchstreichen',8,a='c',rot=90)
    p.t(38,end+16,'Bremszettel ausgefertigt:',8); p.t(38,end+32,'(Name)',8); p.line(75,end+34,300,end+34)
    p.t(560,end+16,'*) betriebsleitende Stelle des EIU verständigen',7,a='r')
    if not fill: return
    p.v(180,end+31,NAME,10)
    p.c.setStrokeColor(INK); p.line(32,y1(31)-3,533,y1(21)+3,1.4); p.c.setStrokeColor(black)  # Reisezuege streichen
    c_=D['c']
    def vals(n,a=None,b_=None,cc=None):
        for xc,val in zip((407,467,532),(a,b_,cc)):
            if val is not None and val!='': p.v(xc,cy(n),val,10)
    lk=D['loks']; hasl=bool(lk)
    Lk=int(c_['LL']+.999) if hasl else None
    vals(1,T,c_['LT'] if hasl else None,c_['GT']); vals(2,BW,c_['LBW'] if hasl else None,c_['GBW']); vals(3,AX,c_['LAX'] if hasl else None,AX+c_['LAX'])
    if D['minbrh'] not in (None,''): vals(4,cc=D['minbrh'])
    vals(5,cc=c_['vorh'])
    if c_['fehl'] is not None: vals(6,cc=c_['fehl'])
    p.c.setFillColorRGB(1,1,1); p.c.rect(382,842-y2(7)+1,181,ys[7][1]-2,stroke=0,fill=1); p.c.setFillColor(black)
    if W: p.v(470,cy(7),' '.join(W[-1]['n'][:4])+' - '+W[-1]['n'][4],10)
    for n,val in ((8,c_['n_einl']),(9,c_['n_mehr']),(10,c_['n_D']),(11,c_['n_K']),(12,0),(14,AX),(15,c_['erf_achsen'])): vals(n,val)
    Lw=int(L+.999); vals(13,Lw,Lk,Lw+(Lk or 0))
    if c_['slow']:
        for xc in (407,532): p.v(xc-14,y1(16)+29,c_['slow'],8)

def abstellung(c,fill):
    rows=SHEET
    c.setPageSize(A5); w,H=A5; p=P(c,H); mark(p,H,fill)
    l,r=28,392
    p.rect(l,22,r-l,522,1.2); p.t(34,48,'Meldezettel Abstellung',15,B); p.line(l,58,r,58,1.5)
    def fld(x1,x2,y,lab): p.line(x1,y,x2,y); p.t((x1+x2)/2,y+9,lab,7,a='c')
    p.t(34,76,'Abgestellt in',11,B); fld(130,295,82,'Betriebsstelle'); fld(310,384,82,'Gleis')
    p.t(34,112,'Abgestellt am',11,B); fld(130,295,118,'Datum'); fld(310,384,118,'Uhrzeit')
    p.t(34,148,'Gewicht/Achsen',11,B); fld(130,178,154,'Tonnen'); p.t(185,151,'t',11,B); fld(198,226,154,'Achsen'); p.t(232,151,'X',11,B); p.t(254,151,'Erstellt',11,B); fld(298,384,154,'Name (Druckschrift)')
    mx=(l+r)/2
    for y in (170,184,204,222,242): p.line(l,y,r,y,1.2 if y in (170,204) else .7)
    p.line(mx,170,mx,204,1.5)
    for x0,t in ((l,'Erstes'),(mx,'Letztes')):
        p.t(x0+4,181,t+' Fahrzeug',9,B); p.t(x0+4+pdfmetrics.stringWidth(t+' Fahrzeug ',B,9),181,'(vier Endziffern)',7)
        cw=(mx-l)/5
        for k in range(1,5): p.line(x0+k*cw,184,x0+k*cw,204)
        p.t(x0+3.5*cw,198,'—',12,B,'c')
    p.t(34,217,'Angaben zur Sicherung',10,B); p.t(386,217,'1) Zutreffendes ankreuzen',7,a='r')
    p.box(34,229,fill and AB.get('sich')=='druck'); p.t(48,236,'Sicherung nur mit Druckluftbremse 1)',9)
    p.line(l,242,r,242); p.box(34,249,fill and AB.get('sich')=='tfz'); p.t(48,256,'Sicherung nur mit Triebfahrzeug 1)',9); p.line(l,262,r,262)
    X=[l,85,140,205]
    for x0 in X[1:]: p.line(x0,262,x0,526,1.2 if x0==205 else .7)
    for k,a in enumerate((['Hemmschuhe','Radvorleger1)'],['Feststell-','bremsen 1)'],['Lastwechsel 1)'])):
        for j,s in enumerate(a): p.t((X[k]+X[k+1])/2,(273 if len(a)>1 else 278)+j*9,s,7,a='c')
    p.t(210,277,'Fahrzeugnummer',10,B); p.t(386,277,'(vier Endziffern)',7,a='r')
    cw=(r-205)/5; y0=286; rh=24
    for i in range(11): p.line(l,y0+i*rh,r,y0+i*rh)
    for k in range(1,5): p.line(205+k*cw,y0,205+k*cw,526)
    for i in range(10):
        yy=y0+i*rh
        for k in range(3): p.box((X[k]+X[k+1])/2-4,yy+8,bool(fill and i<len(rows) and rows[i]['a'].get(('hemm','fest','lw')[k])),8)
        p.t(205+3.5*cw,yy+16,'—',11,B,'c')
    p.t(r,540,'Fortsetzung auf der Rückseite',7,a='r'); p.t(l,558,'VBRW.5351V01 Meldezettel Abstellung',9)
    if not fill: return
    def num(x0,cwid,y,n):
        d=n[3]
        for k,ch in enumerate(d): p.v(x0+(k+.5)*cwid,y,ch,11)
        p.v(x0+4.5*cwid,y,n[4],11)
    p.v(212,79,AB.get('bst',''),maxw=150); p.v(347,79,AB.get('gleis','')); p.v(212,115,DATE); p.v(347,115,AB.get('uhrzeit','')); p.v(154,151,T); p.v(212,151,AX); p.v(341,151,NAME,maxw=80)
    if W: num(l,(mx-l)/5,199,W[0]['n']); num(mx,(mx-l)/5,199,W[-1]['n'])
    for i,rw in enumerate(rows[:10]): num(205,cw,y0+i*rh+17,rw['n'])

def zugvorbereitung(c,fill):
    c.setPageSize(A4); w,H=A4; p=P(c,H); mark(p,H,fill)
    p.t(40,38,'VDV-Schrift',9,B)
    p.rect(40,45,515,58); p.line(40,72,555,72); p.line(300,45,300,72); p.line(440,72,440,103)
    p.t(45,61,'Betriebsregelwerk EVU',9,B); p.t(550,58,'Regelungen zum Vorbereiten der Züge und',9,B,'r'); p.t(550,69,'Rangierfahrten',9,B,'r')
    p.t(45,85,'Vorbereiten der Züge',9,B); p.t(45,98,'Vordruck Meldezettel Zugvorbereitung',9,B); p.t(550,85,'BRW.4321V01',9,B,'r'); p.t(550,98,'Seite 1 von 1',9,B,'r')
    p.rect(52,118,491,626,1)
    p.rect(62,135,471,85)
    p.t(68,162,'Meldezettel Zugvorbereitung für Zug',10,B); p.line(282,166,385,166); p.t(333,175,'Zugnummer',7,a='c'); p.t(395,162,'am',10,B); p.line(420,166,525,166); p.t(472,175,'Datum des Verkehrstages',7,a='c')
    p.line(80,200,400,200); p.t(240,209,'Betriebsstelle',7,a='c'); p.line(420,200,525,200); p.t(472,209,'Gleis',7,a='c')
    p.rect(62,226,471,134); p.t(68,240,'Angaben zum Zug 1)',10,B); p.line(62,244,533,244); p.line(62,296,533,296); p.line(298,244,298,335); p.line(62,335,533,335)
    p.box(68,251,fill and V.get('pap')==1); p.t(79,258,'Beförderungs-/Begleitpapiere vollzählig',8.5)
    p.box(68,275,fill and V.get('pap')==2); p.t(79,282,'Zug verkehrt ohne Beförderungs-/Begleitpapiere',8.5)
    p.box(304,251,fill and V.get('ba')==1); p.t(315,258,'Beförderungsanordnung(en) vollzählig',8.5)
    p.box(304,275,fill and V.get('ba')==2); p.t(315,282,'Zug verkehrt mit Dauer-Beförderungsanordnung',8.5); p.t(315,292,'oder ohne Beförderungsanordnung(en)',8.5)
    p.t(68,308,'Nummer des ersten Fahrzeuges des Wagenzuges',7.5,B); p.t(304,308,'Nummer des letzten Fahrzeuges des Wagenzuges',7.5,B)
    for x0 in (68,304):
        for k in range(14): p.line(x0+k*16,325,x0+k*16,331,.4)
        p.line(x0,331,x0+208,331,.4)
    p.t(68,352,'Angaben zum Zug bestätigt',9,B); p.line(240,352,525,352); p.t(382,358,'Name (Druckschrift)',6.5,a='c')
    p.rect(62,366,471,238); p.t(68,379,'Durchgeführte Tätigkeiten der Zugvorbereitung',10,B); p.line(62,383,533,383)
    p.t(68,395,'Tätigkeit',8,B); p.t(290,395,'Auftrag 2)',8,B); p.t(345,395,'Datum',8,B); p.t(412,395,'Uhrzeit',8,B); p.t(458,395,'Name (Druckschrift)',7.5,B)
    acts=['1. ordnungsgemäßer Kuppelzustand geprüft','2. wagentechnische Behandlung Stufe ___ durchgeführt','3. volle Bremsprobe durchgeführt','4. Schlusssignal angebracht','5. Nummer der Beförderungsanordnung(en) dem','6. Triebfahrzeug(e) gekuppelt','7. Sicherung gegen unbeabsichtigtes Bewegen aufgehoben','8. vereinfachte Bremsprobe durchgeführt']
    acts_v=V.get('acts') or [{} for _ in range(8)]
    for i,a in enumerate(acts):
        y=418+i*24
        p.t(68,y,a,8.5,maxw=232)
        if i==4: p.t(80,y+10,'Fahrdienstleiter mitgeteilt',8.5)
        p.box(309,y-7,bool(fill and acts_v[i].get('s')=='offen'))
        p.line(340,y+2,400,y+2); p.line(410,y+2,448,y+2); p.line(458,y+2,525,y+2)
        if fill and acts_v[i].get('s')=='ok':
            p.v(370,y,DATE,8.5); p.v(429,y,acts_v[i].get('t',''),8.5); p.v(492,y,acts_v[i].get('name') or NAME,9,maxw=64)
    if fill and V.get('stufe'): p.v(pdfmetrics.stringWidth('2. wagentechnische Behandlung Stufe ',R,8.5)+73,441,V['stufe'],9)
    p.rect(62,610,471,126); p.t(68,623,'Noch auszuführende Zusatzarbeiten für den Abschluss der Zugvorbereitung',9.5,B); p.line(62,627,533,627)
    p.t(68,640,'Lfd. Nr.',8,B); p.t(115,640,'Auftrag',8,B); p.t(525,640,'Erledigt (Name)',8,B,'r')
    for i in range(5):
        y=662+i*17; p.line(68,y,100,y); p.line(115,y,440,y); p.line(455,y,525,y)
    if fill:
        for i,tx in enumerate([z for z in (V.get('zusatz') or []) if z][:5]): p.v(84,659+i*17,i+1,10); p.v(118,659+i*17,tx,10,a='l',maxw=320)
    p.t(52,758,'1) Zutreffendes ankreuzen',8); p.t(52,770,'2) Ankreuzen, sofern noch Zusatzarbeiten auszuführen sind, und diese im unteren Teil eintragen',8)
    p.t(52,790,'VBRW.4321V01 Meldezettel Zugvorbereitung',8)
    if not fill: return
    p.v(333,162,ZUG,13); p.v(472,162,DATE,12); p.v(240,196,V.get('bst') or VON,13,maxw=300); p.v(472,196,V.get('gleis',''),13); p.v(382,350,NAME,9,maxw=140)
    for x0,wg in (((68,W[0]),(304,W[-1])) if W else ()):
        d=''.join(wg['n']); d=d[:11]+'-'+d[11]
        for k,ch in enumerate(d): p.v(x0+8+k*16,326,ch,12)



def render(d, kinds, fill=True):
    """kinds: Liste aus wagenliste, bremszettel, abstellung, zugvorbereitung -> PDF-Bytes"""
    global CH, LAST, SHEET
    with LOCK:
        bind(d)
        buf = io.BytesIO(); c = canvas.Canvas(buf)
        c.setTitle('Zug ' + d['zug']); c.setAuthor(d['name'])
        for k in kinds:
            if k == 'wagenliste':
                per = 29; chunks = [W[i:i + per] for i in range(0, len(W), per)] or [[]]
                for n, ch in enumerate(chunks):
                    CH, LAST = ch, n == len(chunks) - 1
                    wagenliste(c, fill); c.showPage()
            elif k == 'bremszettel':
                bremszettel(c, fill); c.showPage()
            elif k == 'abstellung':
                rws = [dict(n=w['n'], a=w['abst']) for w in W if any((w['abst'] or {}).values())]
                sheets = [rws[i:i + 10] for i in range(0, len(rws), 10)] or [[]]
                for sh in sheets:
                    SHEET = sh; abstellung(c, fill); c.showPage()
            elif k == 'zugvorbereitung':
                zugvorbereitung(c, fill); c.showPage()
        c.save()
        return buf.getvalue()
