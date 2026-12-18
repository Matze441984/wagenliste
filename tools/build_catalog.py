"""Baut catalog.json + Seitenbilder aus GCU-Excel und AVV-Anlage-9-PDF.
Aufruf: python3 tools/build_catalog.py <GCU.xlsx> <AVV.pdf>"""
import subprocess,re,json,sys,openpyxl,warnings,os
warnings.filterwarnings('ignore')
XLSX,PDF=sys.argv[1],sys.argv[2]
OUT=os.path.join(os.path.dirname(__file__),'..','frontend','catalog')
heads={};dmg={}
for r in list(openpyxl.load_workbook(XLSX,read_only=True)['Complete'].iter_rows(values_only=True))[1:]:
    (heads if r[1]=='head' else dmg)[str(r[0])]=r
pages={};meas={};cre=re.compile(r'^\d+(\.\d+)*$')
for pg in range(5,66):
    lines=subprocess.run(['pdftotext','-f',str(pg),'-l',str(pg),'-layout',PDF,'-'],capture_output=True,text=True).stdout.split('\n')
    hdr=[l for l in lines if 'Maßnahmen' in l and 'Code' in l]
    if not hdr: continue
    h=hdr[0]; cc=h.index('Code'); mc=h.index('Maßnahmen'); fc=h.index('Fehler'); last=None
    for l in lines:
        if l is hdr[0]: continue
        tok=[(m.start(),m.group()) for m in re.finditer(r'\S+',l[:cc+10])]
        t=next(((s,w) for s,w in tok if cre.match(w) and cc-14<=s<=cc+8),None)
        if t and t[1] in dmg or (t and cre.match(t[1])):
            code=t[1]; last=code; pages.setdefault(code,pg)
            m=l[mc-6:fc-2].strip() if len(l)>mc else ''
            if m and code not in meas: meas[code]=m
        elif last and len(l)>mc and l[mc-6:fc-2].strip() and not l[:mc-6].strip():
            if last in meas: meas[last]+=' '+l[mc-6:fc-2].strip()
out=[]
for c,r in dmg.items():
    parts=c.split('.')
    bc=[heads['.'.join(parts[:i])][3] for i in range(1,len(parts)) if '.'.join(parts[:i]) in heads]
    out.append(dict(c=c,k=r[2],de=r[3],m=meas.get(c,''),p=pages.get(c),b=bc))
os.makedirs(OUT+'/pages',exist_ok=True)
json.dump(out,open(OUT+'/catalog.json','w'),ensure_ascii=False,separators=(',',':'))
used=sorted({o['p'] for o in out if o['p']})
for pg in range(min(used),max(used)+1):
    subprocess.run(['pdftoppm','-f',str(pg),'-l',str(pg),'-r','110','-jpeg','-jpegopt','quality=72','-singlefile',PDF,f'{OUT}/pages/{pg:03d}'],check=True)
for pg in (104,105,106,107): subprocess.run(["pdftoppm","-f",str(pg),"-l",str(pg),"-r","110","-jpeg","-jpegopt","quality=72","-singlefile",PDF,f"{OUT}/pages/{pg}"],check=True)
print(len(out),'Codes;',sum(1 for o in out if o['p']),'mit Seite;',sum(1 for o in out if o['m']),'mit Maßnahme; Seiten',min(used),max(used))
