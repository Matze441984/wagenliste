# Legt erfundene Beispieldaten in einer LEEREN Testdatenbank an (nie gegen den echten Server laufen lassen).
import httpx,datetime,sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parents[2]/'backend')); import calc
B='http://localhost:8099/api'
def C(n):
    c=httpx.Client(base_url=B,trust_env=False,timeout=60); assert c.post('/login',json=dict(username=n,password='pw123456')).status_code==200; return c
def J(r): assert r.status_code==200,(r.request.url,r.text); return r.json()
nr=lambda p:next(p+str(i) for i in range(10) if calc.check_ok(p+str(i)))
a=C('admin'); J(a.put('/me',json=dict(name='Administrator')))
for n,x,r,al in (('dispo','Dispo Muster','dispo',0),('wm','Wagenmeister Muster','wagenmeister',1),('erika','Erika Muster','user',0),('max','Max Muster','user',0)): J(a.post('/users',json=dict(username=n,name=x,password='pw123456',role=r,alle_listen=bool(al))))
e,m,d,w=C('erika'),C('max'),C('dispo'),C('wm')
T={'Eaos':dict(gattung='Eaos',achsen=4,laenge=14.04,eigengewicht=21.5,bremsart='lastwechsel',bw_leer=24,bw_beladen=54,umstellgewicht=48,sohle='K',hb_art='boden',hb_kn=35,vmax=100),
 'Res':dict(gattung='Res',achsen=4,laenge=19.9,eigengewicht=24.5,bremsart='automatisch',bw_max=58,sohle='LL',hb_art='boden',hb_kn=40,vmax=120),
 'Fccpps':dict(gattung='Fccpps',achsen=2,laenge=9.64,eigengewicht=12.2,bremsart='lastwechsel',bw_leer=13,bw_beladen=28,umstellgewicht=24,sohle='K',hb_art='buehne',hb_kn=21,vmax=100),
 'Kls':dict(gattung='Kls',achsen=2,laenge=13.86,eigengewicht=12.8,bremsart='fest',bw_fest=14,sohle='GG',hb_art='',vmax=100)}
def W(art,p,n): return [J(e.post('/wagons',json=dict(T[art],nummer=nr(f'{p}{i:03d}'))))['id'] for i in range(1,n+1)]
ea=W('Eaos','31805320',14); re_=W('Res','31803936',10); fc=W('Fccpps','40806950',9); kl=W('Kls','21803331',4)
L=[J(a.post('/locos',json=dict(nummer=nr(n),name=x,gewicht=g,achsen=ax,laenge=l,bw=dict(G=g*.7//1,P=g*.9//1),hb_art='feststell')))['id'] for n,x,g,ax,l in (('92801261901','Lok 1',84,4,18.9),('92801295902','Lok 2',62,4,15.0),('92801203903','Lok 3',80,4,18.0))]
def D(c,i,t,code=None): J(c.post(f'/wagons/{i}/damages',json=dict(text=t,code=code)))
D(e,ea[2],'Bremssohle an Achse 3 rechts abgenutzt'); D(m,fc[4],'Seitenklappe schließt nicht'); D(w,kl[0],'Rungenverschluss verbogen'); D(e,re_[7],'Anschrift unleserlich')
x=J(w.get('/damages?status=offen'))['rows']; J(w.put(f"/damages/{next(y['id'] for y in x if y['wagon_id']==re_[7])}",json=dict(status='behoben')))
K=lambda t,*i:[f'{t}{y}' for y in i]
S=lambda g,k: J(d.post('/abstellplan/setzen',json=dict(gleis=g,fahrzeuge=k)))
S('30',K('w',*ea[:5])); S('31',K('w',*re_[:3])); S('36',K('w',*fc[:6])); S('9',K('w',*re_[4:8])); S('35',K('l',L[1])); S('A1',K('w',kl[0]))
J(d.post('/abstellplan/fremd',json=dict(text='Fremder Kesselwagen',laenge=12.5,gleis='9'))); 
for g,l in (('30',210),('31',240),('32',260),('36',190)): J(a.put('/abstellplan/gleise/'+g,json=dict(name=g,laenge=l,aktiv=True)))
J(d.put('/abstellplan/weichen/102',json=dict(name='102',lage=0,grund=0))); J(d.put('/abstellplan/weichen/106',json=dict(name='106',gesperrt=True)))
J(d.post('/abstellplan/verschieben',json=dict(gleis='36',fahrzeuge=K('w',*fc[:2]),ort=.35)))   # zeigt eine Lücke
J(d.post('/abstellplan/farbe',json=dict(fahrzeuge=K('w',*fc[:2]),farbe=5))); J(d.post('/abstellplan/farbe',json=dict(fahrzeuge=K('w',*fc[3:5]),farbe=4)))
J(d.put('/abstellplan/farben',json=dict(texte=['','','','Firma Muster','Eigene Wagen','','',''])))
h=datetime.date.today(); iso=lambda n:(h+datetime.timedelta(n)).isoformat()
def Z(c,zug,tag,von,nach,ws,loks=(),lad=0,minb=65,abst=None,vorb=None,name=''):
    dd=dict(zug=zug,datum=iso(tag),name=name,von=von,nach=nach,minbrh=minb,vmax=100,bremsstellung='P',gefahrgut=False,wagons=[dict(id=i,lad=lad,abst=dict(fest=True) if j<2 else {}) for j,i in enumerate(ws)],loks=[dict(id=i) for i in loks],abst=abst or dict(sich='druck'),vorb=vorb or {})
    return J(c.post('/trains',json=dict(titel=f"Zug {zug} · {(h+datetime.timedelta(tag)).strftime('%d.%m.%Y')}",data=dd)))['id']
z1=Z(e,'4711',0,'Göppingen','Ulm Hbf',ea[8:12]+re_[8:10],[L[0]],lad=32,name='Erika Muster',vorb=dict(bst='Göppingen',gleis='10',pap=1,stufe='1',acts=[dict(s='ok',t='05:40',name=''),dict(s='ok',t='05:55',name=''),dict(s='ok',t='06:10',name='')]+[dict(s='',t='',name='')]*5,zusatz=['']*5))
z2=Z(m,'4712',0,'Plochingen','Göppingen',kl[1:4]+fc[6:8],[L[2]],name='Max Muster',abst=dict(bst='Göppingen',gleis='32',uhrzeit='08:15',sich='druck'))
z3=Z(m,'4700',0,'Göppingen','Stuttgart',re_[:3],[L[0]],lad=40,name='Max Muster'); J(m.post(f'/trains/{z3}/close'))
z4=Z(e,'4720',1,'Göppingen','Kornwestheim',ea[:2]+ea[5:7],[L[0]],lad=10,minb=120,name='Erika Muster')
z5=Z(e,'4690',-1,'Ulm Hbf','Göppingen',ea[:5],[L[2]],name='Erika Muster',abst=dict(bst='Göppingen',gleis='30',uhrzeit='14:20',sich='druck')); J(e.post(f'/trains/{z5}/close'))
J(d.post('/abstellplan/vorschlag-ausblenden',json=dict(fahrzeuge=K('w',*ea[:5]))))
print(z1,z2,z3,z4,z5, J(e.get(f'/trains/{z1}/calc'))['warn'],[v['nummer'] for v in J(d.get('/abstellplan'))['vorschlaege']])
ma=[J(e.post('/wagons',json=dict(T['Res'],gattung='Bau',laenge=l,eigengewicht=g,nummer=nr(f'9980912340{i}'))))['id'] for i,(l,g) in enumerate(((17.5,42),(21.2,56),(15.8,38)),1)]
J(e.post('/gruppen',json=dict(name='Stopfmaschine 1',fahrzeuge=K('w',*ma)))); z6=Z(e,'4730',2,'Göppingen','Plochingen',kl[1:2],name='Erika Muster')
import json; json.dump(dict(z6=z6,z1=z1,z2=z2,z5=z5,ea=ea,re=re_,kl=kl,nr=nr('31805320003')),open(sys.argv[1]+'/ids.json','w'))
for k in ('wagenliste','bremszettel','zugvorbereitung'): open(f'{sys.argv[1]}/{k}.pdf','wb').write(e.get(f'/trains/{z1}/pdf/{k}').content)
open(sys.argv[1]+'/abstellung.pdf','wb').write(e.get(f'/trains/{z5}/pdf/abstellung').content)
