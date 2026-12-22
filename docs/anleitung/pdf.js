// anleitung.html -> frontend/Bedienungsanleitung.pdf; Kapitelnummern und Seitenzahlen im Inhalt werden hier eingesetzt
const {chromium}=require('playwright'),fs=require('fs'),{execFileSync}=require('child_process');
(async()=>{const D=__dirname,out=D+'/../../frontend/Bedienungsanleitung.pdf',b=await chromium.launch(),p=await b.newPage();let seiten=[];
let roh=fs.readFileSync(D+'/anleitung.html','utf8'),n=0,kap=[];roh=roh.replace(/<h2( class="neu")?>(.*?)<\/h2>/g,(m,c,t)=>{n++;kap.push(`${n} ${t}`);return `<h2${c||''} id="k${n}">${n} ${t}</h2>`});
for(let r=0;r<2;r++){fs.writeFileSync(D+'/_tmp.html',roh.replace('<!--TOC-->',kap.map((t,i)=>`<a href="#k${i+1}"><span>${t}</span><span>${seiten[i]||'0'}</span></a>`).join('')));
await p.goto('file://'+D+'/_tmp.html');const fehlt=await p.evaluate(()=>[...document.images].filter(i=>!i.naturalWidth).map(i=>i.src));if(fehlt.length)throw Error('Bild fehlt '+fehlt);
await p.pdf({path:out,preferCSSPageSize:true,printBackground:true,tagged:true,outline:true,displayHeaderFooter:true,headerTemplate:'<span></span>',footerTemplate:'<div style="font:8px sans-serif;color:#667;width:100%;padding:0 17mm;display:flex;justify-content:space-between"><span>Wagenliste – Bedienungsanleitung</span><span>Seite <span class="pageNumber"></span> von <span class="totalPages"></span></span></div>'});
const s=execFileSync('pdftotext',['-layout',out,'-'],{encoding:'utf8',maxBuffer:1e8}).split('\f');seiten=kap.map(t=>s.findIndex((x,i)=>i>0&&x.split('\n').some(z=>z.trim()===t))+1);}
fs.unlinkSync(D+'/_tmp.html');console.log(kap.map((t,i)=>t+' S.'+seiten[i]).join('\n'));await b.close()})()
