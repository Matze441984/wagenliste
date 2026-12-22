'use strict';
// ================= Abstellplan Göppingen (ansehen: alle, Fahrzeuge: Dispo/Wagenmeister/Admin, Gleise, Weichen und Farben: Dispo/Admin) =================
// Nutzt die Helfer aus app.js. Zeichnung und Zustand kommen fertig vom Server (/api/abstellplan).
const PL = { sel: new Map(), akt: '30', q: '', ende: 'rechts', wahl: false }; // sel: Schlüssel (w12 Wagen, l3 Lok, f4 fremd) -> Fahrzeug
const PRI = { W: [-1, 0], E: [1, 0], NE: [.62, -.78], NW: [-.62, -.78], SE: [.62, .78], SW: [-.62, .78] };

async function planView(app) {
  let P = null, seq = 0, treffer = [], zieht = false;
  app.innerHTML = layout('abstellplan', `<div class="row"><h1>Abstellplan Göppingen</h1><span class="sp" style="flex:1"></span><input id="pq" type="search" placeholder="Fahrzeug suchen (Nummer, Gattung)" style="max-width:300px"><button id="pneu" hidden>+ Fahrzeug</button></div>
  <p class="muted" style="margin-top:0">Zeigt, was Dispo und Wagenmeister eingetragen haben. Kein Nachweis, dass ein Gleis frei ist. Weichen werden hier nur eingetragen, nicht gestellt.</p>
  <div id="ptr"></div><div id="psel" class="planbar" hidden></div>
  <div class="card"><div id="pkopf"></div><div class="scroll"><svg id="ps" class="plan" viewBox="0 15 1800 625" font-family="system-ui,sans-serif"></svg></div>
   <div class="muted planleg"><i class="fw"></i>Wagen<i class="fs"></i>offener Schaden<i class="fe"></i>in einem Zug eingeplant<i class="fa"></i>vermutlich abgefahren<i class="fl"></i>Lok<i class="wl"></i>eingetragene Weichenlage<i class="wq"></i>Lage nicht eingetragen<i class="wx"></i>Weiche nicht benutzbar<span id="pfl"></span></div></div>
  <div class="card" id="pd"></div><div id="pweg"></div><div id="pvor"></div>
  <details class="card" id="pv"><summary><b>Verlauf</b></summary><input id="pvq" placeholder="Wagennummer, Gleis, Weiche oder Name" style="max-width:340px;margin:8px 0"><div id="pvl"></div></details>`);
  const da = () => $('#ps') && route()[0] === 'abstellplan';
  const G = k => P.gleise.find(g => g.id === k), W = k => P.weichen.find(w => w.id === k), BG = k => P.bild.gleise.find(g => g.id === k), BW = k => P.bild.weichen.find(w => w.id === k);
  const auf = k => P.fahrzeuge.filter(f => f.gleis === k), lang = a => a.reduce((s, f) => s + (f.laenge || 0), 0);
  const gruppe = k => P.gruppen.find(g => g.fz.some(f => f.key === k));
  const glieder = f => { const g = gruppe(f.key); return g ? g.fz.map(x => P.fahrzeuge.find(y => y.key === x.key) || x) : [f]; };
  // Fahrzeuge eines Gleises in Blöcken: feste Gruppen zusammen, sonst einzeln. ganz = vollständig und ohne Lücke
  const bloecke = fs => { const b = []; for (const f of fs) { const g = gruppe(f.key), v = b[b.length - 1]; if (g && v && v.g === g) v.fs.push(f); else b.push({ g, fs: [f] }); } b.forEach(x => { x.ganz = !!x.g && x.fs.length === x.g.fz.length && x.fs.every((f, i) => !i || f.ort - x.fs[i - 1].ort - x.fs[i - 1].breite < 1e-4); }); return b; };
  const nr = f => f.fremd ? f.nummer : fmtN(f.nummer), nmr = f => esc(nr(f)); // Freitext nie als Wagennummer formatieren, in HTML immer nmr()
  const m0 = x => Math.round(x).toLocaleString('de-DE');
  // Eigene Farbe (c1 bis c8) ersetzt nur Blau und Schwarz, der Zustand (fa/fs/fe) bleibt dann als Streifen sichtbar
  const zust = f => f.weg ? 'fa' : f.schaeden ? 'fs' : f.eingeplant ? 'fe' : '';
  const klasse = f => f.farbe ? `fc c${f.farbe} ${zust(f) && 'z' + zust(f)}` : zust(f) || (f.lok ? 'fl' : 'fw'), farbName = f => { const c = f.farbe && P.farben[f.farbe - 1]; return c && (c.text || c.name); };
  const zugl = z => z.id ? `<a href="#/zug/${z.id}">${esc(z.titel)}</a>` : esc(z.titel);
  const info = f => [f.schaeden ? `${f.schaeden} offene${f.schaeden > 1 ? ' Schäden' : 'r Schaden'}` : '', f.weg ? 'vermutlich abgefahren: ' + f.weg.titel : '', f.eingeplant ? 'eingeplant: ' + f.eingeplant.titel : ''].filter(Boolean);
  const lageT = (id, l) => l == null ? 'nicht eingetragen' : BW(id).schenkel[l].text;

  const load = async () => {
    const my = ++seq, r = await api('/abstellplan'); if (my !== seq || !da()) return;
    P = r; const neu = new Map(P.fahrzeuge.map(f => [f.key, f]));
    for (const [k, f] of PL.sel) { if (neu.has(k)) PL.sel.set(k, neu.get(k)); else if (f.gleis) PL.sel.delete(k); }
    if (!P.darf_fz) PL.sel.clear(); if (!P.darf) PL.wahl = false;
    if (!G(PL.akt)) PL.akt = '30';
    draw(); if ($('#pv').open) verlauf();
  };
  const tu = (pfad, body, text, method = 'POST') => run(async () => {
    try { await api('/abstellplan/' + pfad, { method, body }); } catch (e) { await load().catch(() => {}); throw e; }
    if (text) toast(text); await load(); return true;
  });

  // ---- Aktionen ----
  const setzen = async (keys, gleis, ende = PL.ende) => {
    const da0 = auf(gleis).filter(f => !keys.includes(f.key));
    if (!await tu('setzen', { fahrzeuge: keys, gleis, ende }, `${keys.length} ${keys.length > 1 ? 'Fahrzeuge' : 'Fahrzeug'} auf Gleis ${G(gleis).name}`)) return;
    keys.forEach(k => PL.sel.delete(k)); PL.akt = gleis; draw();
    const l = G(gleis).laenge, s = lang(auf(gleis)); if (l && s > l) toast(`Gleis ${G(gleis).name} ist überbelegt: ${m0(s)} m bei ${m0(l)} m Nutzlänge`, true);
    if (da0.length && auf(gleis).some(f => f.weg)) toast('Auf dem Gleis stehen noch Fahrzeuge, die vermutlich abgefahren sind', true);
  };
  // Reihenfolge der Auswahl: wie im Gleis (Plan von links nach rechts), Neues in Auswahlreihenfolge
  const selKeys = () => { const p = P.fahrzeuge.map(f => f.key); return [...PL.sel.keys()].sort((a, b) => (p.indexOf(a) < 0 ? 1e6 : p.indexOf(a)) - (p.indexOf(b) < 0 ? 1e6 : p.indexOf(b))); };
  const schieben = d => { // Auswahl im angezeigten Gleis um einen Platz verschieben
    const a = bloecke(auf(PL.akt)).map(b => b.fs.map(f => f.key)), s = b => PL.sel.has(b[0]);
    if (d < 0) { for (let i = 1; i < a.length; i++) if (s(a[i]) && !s(a[i - 1])) [a[i], a[i - 1]] = [a[i - 1], a[i]]; }
    else for (let i = a.length - 2; i >= 0; i--) if (s(a[i]) && !s(a[i + 1])) [a[i], a[i + 1]] = [a[i + 1], a[i]];
    if (a.flat().join() !== auf(PL.akt).map(f => f.key).join()) tu('reihenfolge', { gleis: PL.akt, fahrzeuge: a.flat() });
  };
  const waehlen = f => { if (!P.darf_fz) return; const aus = PL.sel.has(f.key); glieder(f).forEach(x => aus ? PL.sel.delete(x.key) : PL.sel.set(x.key, x)); };
  const weg = (keys, abgefahren) => tu('entfernen', { fahrzeuge: keys, abgefahren }, abgefahren ? 'Als abgefahren ausgetragen' : 'Aus dem Plan genommen');

  function weicheDlg(id) {
    const w = W(id), b = BW(id), l = b.schenkel, name = isNaN(w.name) && w.name === id ? `ohne Nummer (${esc(w.name)})` : esc(w.name), nah = /^L\d$/.test(id);
    const d = modal(`<div class="row"><h2 style="margin:0">Weiche ${name}</h2><span class="sp" style="flex:1"></span><button class="sec sm" id="wzu">Schließen</button></div>
     <p>Eingetragene Lage: <b>${esc(lageT(id, w.lage))}</b>${w.gesperrt ? ' <span class="badge red">nicht benutzbar</span>' : ''}<br><span class="muted">Grundstellung: ${esc(lageT(id, w.grund))}</span></p>
     ${P.darf ? `<div class="row" id="wl">${l.map((x, i) => `<button class="${w.lage === i ? '' : 'sec'}" data-l="${i}" ${w.gesperrt && w.lage !== i && w.lage != null ? 'disabled' : ''}>${esc(x.text)}${w.lage === i ? ' ✓' : ''}</button>`).join('')}</div>
     ${w.gesperrt ? '<p class="muted">Zum Umstellen zuerst wieder als benutzbar eintragen.</p>' : ''}
     <div class="grid" style="margin-top:12px"><div><label>Grundstellung</label><select id="wg"><option value="">nicht eingetragen</option>${l.map((x, i) => `<option value="${i}" ${w.grund === i ? 'selected' : ''}>${esc(x.text)}</option>`).join('')}</select></div><div><label>Bezeichnung</label><input id="wn" maxlength="20" value="${esc(w.name)}"></div><div><label>&nbsp;</label><label style="font-size:15px"><input type="checkbox" id="wx" ${w.gesperrt ? 'checked' : ''}> nicht benutzbar</label></div></div>
     <p><button class="sec" id="ws">Angaben speichern</button>${w.lage != null && !w.gesperrt ? ' <button class="sec" id="wleer">Lage unbekannt</button>' : ''}</p>` : ''}${nah ? '<p class="muted">Im Lageplan hat diese Weiche keine Nummer.</p>' : ''}<p class="muted">Nur Eintrag im Plan. Die Weiche selbst wird davon nicht gestellt.</p>`);
    $('#wzu', d).onclick = closeModal; if (!P.darf) return;
    const put = (x, t) => tu('weichen/' + encodeURIComponent(id), { name: w.name, lage: w.lage, grund: w.grund, gesperrt: w.gesperrt, ...x }, t, 'PUT');
    const stelle = async lage => {
      const pg = P.prellbock.gleis; // Weg zum Prellbock: dort können Fahrzeuge bis in die Weiche stehen
      if (P.prellbock.weichen.includes(id) && pg && auf(pg).length && !confirm(`Auf Gleis ${G(pg).name} stehen ${auf(pg).length} Fahrzeuge. Das Gleis ist über Weiche ${w.name} bis zum Prellbock eingetragen, sie können bis in die Weiche reichen.\n\nLage trotzdem ändern?`)) return;
      if (await put({ lage }, `Weiche ${w.name}: ${lageT(id, lage)}`)) closeModal();
    };
    $$('#wl [data-l]', d).forEach(x => x.onclick = () => +x.dataset.l === w.lage ? closeModal() : stelle(+x.dataset.l));
    if ($('#wleer', d)) $('#wleer', d).onclick = () => stelle(null);
    $('#ws', d).onclick = async () => { if (await put({ name: $('#wn', d).value, grund: $('#wg', d).value === '' ? null : +$('#wg', d).value, gesperrt: $('#wx', d).checked }, 'Gespeichert')) closeModal(); };
  }

  function farbeDlg() {
    const ks = [...PL.sel.keys()], n = ks.length; if (!n) return closeModal();
    const d = modal(`<h2>Farbe für ${n} ${n > 1 ? 'Fahrzeuge' : 'Fahrzeug'}</h2><p class="muted">Schaden, eingeplant und abgefahren bleiben als Streifen sichtbar. Bei festen Gruppen gilt die Farbe für alle Fahrzeuge.</p>
     <div class="farben">${P.farben.map(c => `<button class="fc c${c.id}" data-c="${c.id}"><b>${esc(c.name)}</b>${c.text ? `<br>${esc(c.text)}` : ''}</button>`).join('')}</div>
     <p class="row"><button class="sec" data-c="">Standard</button><button class="sec" id="fbd">Bedeutungen ändern</button><button class="sec" id="fzu">Abbrechen</button></p>`);
    $$('[data-c]', d).forEach(b => b.onclick = async () => { if (await tu('farbe', { fahrzeuge: ks, farbe: +b.dataset.c || null }, b.dataset.c ? 'Farbe gesetzt' : 'Standardfarbe gesetzt')) { closeModal(); PL.sel.clear(); draw(); } });
    $('#fbd', d).onclick = () => farbTexteDlg(farbeDlg); $('#fzu', d).onclick = closeModal;
  }
  function farbTexteDlg(zurueck) {
    const d = modal(`<h2>Bedeutung der Farben</h2><p class="muted">Steht in der Legende unter dem Plan. Leer lassen, wenn die Farbe keine feste Bedeutung hat.</p>
     ${P.farben.map(c => `<div class="glied"><i class="fc c${c.id} fprobe"></i><label for="ft${c.id}" style="width:80px;margin:0">${esc(c.name)}</label><input id="ft${c.id}" class="ft" maxlength="40" style="flex:1;min-width:150px" value="${esc(c.text)}"></div>`).join('')}
     <p class="row"><button id="fts">Speichern</button><button class="sec" id="ftz">Abbrechen</button></p>`);
    const raus = () => zurueck ? zurueck() : closeModal();
    $('#ftz', d).onclick = raus; $('#fts', d).onclick = async () => { if (await tu('farben', { texte: $$('.ft', d).map(i => i.value) }, 'Gespeichert', 'PUT')) raus(); };
  }
  function farbLegende() {
    const da1 = new Set(P.fahrzeuge.map(f => f.farbe));
    $('#pfl').innerHTML = P.farben.filter(c => c.text || da1.has(c.id)).map(c => `<span class="fle"><i class="fc c${c.id}"></i>${esc(c.text || c.name)}</span>`).join('') + (P.darf ? ' <button class="sec sm" id="pfb">Farben benennen</button>' : '');
    if ($('#pfb')) $('#pfb').onclick = () => farbTexteDlg();
  }

  // Fremdes Fahrzeug nur mit Freitext und Länge (f: vorhandenes ändern), von hier aus auch Neuanlage in der Datenbank
  function fremdDlg(f, text = '') {
    const d = modal(`<h2>${f ? 'Fremdes Fahrzeug ändern' : 'Fahrzeug eintragen'}</h2><p class="muted">Fremde Wagen und Loks ohne Stammdaten: Freitext und Länge genügen.</p>
     <div class="grid"><div style="grid-column:1/-1"><label>Bezeichnung (Freitext)</label><input id="xt" maxlength="60" value="${esc(f ? f.nummer : text)}" placeholder="z. B. Nummer, Bauart oder Eigentümer"></div><div><label>Länge (m)</label><input id="xl" inputmode="decimal" value="${f ? String(f.laenge).replace('.', ',') : ''}"></div>
     <div><label>Art</label><select id="xa"><option value="">Wagen</option><option value="1" ${f && f.lok ? 'selected' : ''}>Lok</option></select></div>
     ${f ? '' : `<div><label>Gleis</label><select id="xg">${P.gleise.filter(g => g.aktiv).map(g => `<option value="${esc(g.id)}" ${g.id === PL.akt ? 'selected' : ''}>Gleis ${esc(g.name)}</option>`).join('')}</select></div><div><label>Seite</label><select id="xe"><option value="links">links anstellen</option><option value="rechts" ${PL.ende === 'rechts' ? 'selected' : ''}>rechts anstellen</option></select></div>`}</div>
     <p class="row"><button id="xs">${f ? 'Speichern' : 'Eintragen'}</button><button class="sec" id="xz">Abbrechen</button></p>
     ${f ? '' : '<hr><p class="muted">Eigene oder öfter vorkommende Fahrzeuge besser mit Stammdaten anlegen, dann funktionieren auch Schäden, Züge und Meldezettel. Danach das Gleis anklicken.</p><p class="row"><button class="sec" id="xw">+ Neuer Wagen in der Datenbank</button><button class="sec" id="xo">+ Neue Lok in der Datenbank</button></p>'}`);
    $('#xt', d).focus(); $('#xz', d).onclick = closeModal;
    $('#xs', d).onclick = async () => {
      const b = { text: $('#xt', d).value, laenge: num($('#xl', d).value), lok: !!$('#xa', d).value };
      if (!b.text.trim() || b.laenge == null) return toast('Bezeichnung und Länge angeben', true);
      if (f) { if (await tu('fremd/' + f.key.slice(1), b, 'Gespeichert', 'PUT')) closeModal(); return; }
      b.gleis = $('#xg', d).value; b.ende = PL.ende = $('#xe', d).value;
      if (!await tu('fremd', b, `Eingetragen auf Gleis ${G(b.gleis).name}`)) return;
      closeModal(); PL.akt = b.gleis; draw(); const l = G(b.gleis).laenge, s = lang(auf(b.gleis)); if (l && s > l) toast(`Gleis ${G(b.gleis).name} ist überbelegt: ${m0(s)} m bei ${m0(l)} m Nutzlänge`, true);
    };
    if (f) return;
    const nimm = x => { PL.sel.set(x.key, P.fahrzeuge.find(y => y.key === x.key) || x); PL.q = $('#pq').value = ''; draw(); };
    const wagen = w => nimm({ key: 'w' + w.id, nummer: w.nummer, gattung: w.gattung, laenge: +w.laenge });
    const start = digits(text).length >= 6 ? digits(text) : '';
    $('#xw', d).onclick = () => run(() => wagonDialog(null, id => id && run(async () => wagen(await api('/wagons/' + id))), start, wagen, 'Vorhandenen Wagen auswählen'));
    $('#xo', d).onclick = () => locoDialog(null, id => run(async () => { LK = await api('/locos'); const l = LK.find(y => y.id === id); nimm({ key: 'l' + l.id, nummer: l.nummer, gattung: l.name || 'Lok', laenge: l.laenge, lok: true }); }));
  }

  // ---- Zeichnen ----
  const svgWeiche = b => {
    const w = W(b.id), pt = (r, n) => `${b.x + PRI[r][0] * n} ${b.y + PRI[r][1] * n}`, off = w.lage == null;
    let h = '';
    if (!off) { const [an, aus] = [b.schenkel[w.lage].ri, b.schenkel[1 - w.lage].ri]; h = `<path class="luecke" d="M${pt(aus, 5)}L${pt(aus, 15)}"/><path class="lage" d="M${pt(b.spitze, 13)}L${b.x} ${b.y}L${pt(an, 17)}"/>`; }
    else h = `<circle class="offen" cx="${b.x}" cy="${b.y}" r="6"/>`;
    if (w.gesperrt) h += `<path class="zu" d="M${b.x - 8} ${b.y - 8}L${b.x + 8} ${b.y + 8}M${b.x + 8} ${b.y - 8}L${b.x - 8} ${b.y + 8}"/>`;
    const [dx, dy, an] = b.nr;
    return `<g class="we" data-w="${esc(b.id)}" tabindex="0" role="button" aria-label="Weiche ${esc(w.name)}"><title>Weiche ${esc(w.name)}: ${esc(lageT(b.id, w.lage))}${w.gesperrt ? ' · nicht benutzbar' : ''}</title><circle class="hit" cx="${b.x}" cy="${b.y}" r="19"/>${h}<text class="wn ${w.gesperrt ? 'x' : ''}" x="${b.x + dx}" y="${b.y + dy}" text-anchor="${an}">${esc(w.name)}</text></g>`;
  };
  function draw() {
    if (!da() || !P || zieht) return; // beim Ziehen nicht neu zeichnen
    const qd = digits(PL.q), ql = PL.q.trim().toLowerCase(), passt = f => !ql || (qd && digits(f.nummer).includes(qd)) || (f.nummer + ' ' + (f.gattung || '') + ' ' + (gruppe(f.key)?.name || '')).toLowerCase().includes(ql);
    farbLegende();
    const aktiv = k => G(k).aktiv, pw = P.prellbock, pgl = pw.gleis;
    // Strecke vom Prellbock über die eingetragenen Weichenlagen
    const weg42 = 'M1300 360' + pw.weichen.map(k => `L${BW(k).x} ${BW(k).y}`).join('');
    let h = P.bild.verbindungen.map(([d, g]) => `<path class="k ${g.some(aktiv) ? '' : 'aus'}" d="${d}"/>`).join('') + P.bild.texte.map(([x, y, a, t]) => `<text class="tx" x="${x}" y="${y}" text-anchor="${a}">${esc(t)}</text>`).join('');
    let vor = '';
    for (const b of P.bild.gleise) {
      const g = G(b.id), fs = auf(b.id), s = lang(fs), br = b.x1 - b.x0, zu = g.laenge && s > g.laenge;
      const bt = g.aktiv && (g.laenge || fs.length) ? (zu ? '⚠ ' : '') + (g.laenge ? `${m0(s)}/${m0(g.laenge)} m` : `${m0(s)} m`) : '', eng = g.name.length * 12 + bt.length * 9 + 12 > br; // zu eng: Länge unter das Gleis
      h += `<g class="gl ${b.id === PL.akt && !PL.wahl ? 'on' : ''} ${g.aktiv ? '' : 'aus'}" data-g="${esc(b.id)}"><rect class="hit" x="${b.x0 - 4}" y="${b.y - 32}" width="${br + 8}" height="46" rx="6"/><path class="g" d="${b.pfad}"/><text class="nr" ${g.name.length * 12 > br ? `x="${b.x1}" text-anchor="end"` : `x="${b.x0 + 2}"`} y="${b.y - 13}">${esc(g.name)}</text>`;
      if (bt) h += `<text class="bel ${zu ? 'v' : ''}" x="${b.x1 - 2}" y="${b.y + (eng ? 25 : -13)}" text-anchor="end">${bt}</text>`;
      for (const w of fs) { h += `<rect class="f ${klasse(w)} ${PL.sel.has(w.key) ? 'sel' : ''} ${passt(w) ? '' : 'dim'}" data-f="${w.key}" x="${b.x0 + w.ort * br}" y="${b.y - 8}" width="${w.breite * br}" height="16" rx="3"><title>${esc([nr(w), w.gattung, gruppe(w.key)?.name, farbName(w), ...info(w)].filter(Boolean).join(' · '))}</title></rect>`; if (w.farbe && zust(w)) h += `<rect class="streif ${zust(w)}" x="${b.x0 + w.ort * br + .5}" y="${b.y + 2}" width="${Math.max(0, w.breite * br - 1)}" height="5.5"/>`; }
      for (const x of bloecke(fs)) if (x.ganz) h += `<rect class="grr" x="${b.x0 + x.fs[0].ort * br - 1}" y="${b.y - 11}" width="${x.fs.reduce((a, f) => a + f.breite, 0) * br + 2}" height="22" rx="5"/>`;
      h += '</g>';
    }
    $('#ps').setAttribute('class', 'plan' + (PL.wahl ? ' wahl' : '') + (PL.sel.size ? ' ziel' : '') + (P.darf_fz ? ' darf' : ''));
    $('#ps').innerHTML = h + (pw.weichen.length ? `<path class="w42" d="${weg42}"/>` : '') + P.bild.weichen.map(svgWeiche).join('');
    $('#pkopf').innerHTML = `<div class="row">${P.darf ? `<button class="${PL.wahl ? '' : 'sec'}" id="pwb">${PL.wahl ? '✓ Auswahl fertig' : 'Gleise auswählen'}</button><button class="sec" id="pgs">Weichen in Grundstellung</button>` : ''}<span>Zum Prellbock (42): <b>${pgl ? 'Gleis ' + esc(G(pgl).name) : 'nicht durchgehend eingetragen'}</b></span></div>
     <p class="muted" style="margin:6px 0">${PL.wahl ? 'Gleis anklicken: durchgezogen = zum Abstellen, gestrichelt = nur Andeutung.' : P.darf_fz ? 'Fahrzeuge anklicken, dann das Zielgleis.' + (P.darf ? ' Weiche anklicken zum Umstellen.' : '') : 'Gleis anklicken, um die Fahrzeuge zu sehen.'}</p>`;
    if (P.darf) {
      $('#pwb').onclick = () => { PL.wahl = !PL.wahl; draw(); };
      $('#pgs').onclick = () => { const w = P.weichen.filter(x => x.grund != null && x.lage !== x.grund && !x.gesperrt); if (!w.length) return toast('Alle Weichen mit eingetragener Grundstellung liegen schon richtig'); if (confirm(`Diese Weichen in Grundstellung eintragen?\n\n${w.map(x => `Weiche ${x.name}: ${lageT(x.id, x.grund)}`).join('\n')}`)) tu('grundstellung', null, 'Grundstellung eingetragen'); };
    }
    $('#pneu').hidden = !P.darf_fz; $('#pneu').onclick = () => fremdDlg(); leiste(); detail(); listen(); trefferListe();
  }
  // Gleis groß: Fahrzeuge an ihrem Platz, mit Maus oder Finger verschiebbar
  const kurz = f => f.lok || f.fremd ? (f.lok && !f.fremd && f.gattung !== 'Lok' ? f.gattung : nr(f)) : nr(f).slice(-5);
  const streifen = (g, fs) => { const b = BG(g.id), m = g.laenge || b.x1 - b.x0; return `<div id="pst" data-gl="${esc(g.id)}" class="${P.darf_fz ? 'darf' : ''}"><div class="bahn ${bloecke(fs).some(x => x.ganz) ? 'mitgr' : ''}" style="min-width:${Math.min(2400, Math.round(m * 2.2))}px">${fs.map(f => `<div class="fz ${klasse(f)} ${PL.sel.has(f.key) ? 'sel' : ''}" data-s="${f.key}" title="${nmr(f)}" style="left:${f.ort * 100}%;width:${f.breite * 100}%"><span>${esc(kurz(f))}</span></div>`).join('')}${bloecke(fs).filter(x => x.ganz).map(x => `<div class="grb" data-k="${x.fs[0].key}" style="left:${x.fs[0].ort * 100}%;width:${x.fs.reduce((a, f) => a + f.breite, 0) * 100}%"><span>${esc(x.g.name)}</span></div>`).join('')}</div></div>${P.darf_fz ? '<div class="muted">Mit Maus oder Finger an die richtige Stelle ziehen. Ausgewählte Fahrzeuge bewegen sich zusammen.</div>' : ''}`; };
  function ziehen(el) {
    let z = null; const ende = () => { z = null; zieht = false; };
    el.onpointerdown = e => {
      if (e.button || zieht) return; e.preventDefault(); el.setPointerCapture(e.pointerId);
      const gl = PL.akt, fs = auf(gl), k = el.dataset.s, gk = glieder({ key: k }).map(f => f.key), mit = x => PL.sel.has(k) ? PL.sel.has(x.key) : gk.includes(x.key);
      let min = -1, max = 1; // Spielraum bis zum Nachbarn oder Gleisende
      fs.forEach((f, i) => { if (!mit(f)) return; const v = fs[i - 1], n = fs[i + 1]; if (!v || !mit(v)) min = Math.max(min, (v ? v.ort + v.breite : 0) - f.ort); if (!n || !mit(n)) max = Math.min(max, (n ? n.ort : 1) - f.ort - f.breite); });
      z = { x: e.clientX, w: el.parentNode.getBoundingClientRect().width, gl, k, fs: fs.filter(mit), min: Math.min(min, 0), max: Math.max(max, 0), um: 0, los: false }; zieht = true;
    };
    el.onpointermove = e => {
      if (!z) return; const px = e.clientX - z.x; if (!z.los && Math.abs(px) < 5) return; z.los = true;
      let um = Math.min(z.max, Math.max(z.min, px / z.w)); const nah = 9 / z.w; // kurz vor dem Nachbarn einrasten
      if (um - z.min < nah) um = z.min; else if (z.max - um < nah) um = z.max;
      z.um = um; z.fs.forEach(f => { const x = $(`#pst [data-s="${f.key}"]`); if (x) x.style.left = (f.ort + um) * 100 + '%'; const y = $(`#pst .grb[data-k="${f.key}"]`); if (y) y.style.left = (f.ort + um) * 100 + '%'; });
    };
    el.onpointerup = async () => {
      if (!z) return; const y = z; ende();
      if (!y.los) { const f = P.fahrzeuge.find(f => f.key === y.k); if (f) waehlen(f); return draw(); }
      if (Math.abs(y.um) < 1e-6) return draw();
      await tu('verschieben', { gleis: y.gl, fahrzeuge: y.fs.map(f => f.key), ort: y.fs[0].ort + y.um });
    };
    el.onpointercancel = () => { if (z) { ende(); draw(); } };
  }
  const karte = f => `<div class="wk ${klasse(f)} ${PL.sel.has(f.key) ? 'sel' : ''}" data-f="${f.key}" ${P.darf_fz ? 'tabindex="0" role="button"' : ''}><b>${nmr(f)}</b>${gruppe(f.key) ? `<div><span class="badge">${esc(gruppe(f.key).name)}</span></div>` : ''}<div class="muted">${esc(f.gattung || '')} · ${f.laenge ? fmtDe(f.laenge) + ' m' : 'Länge unbekannt'}${f.schaeden ? `<br><span class="err">⚠ ${f.schaeden} offene${f.schaeden > 1 ? ' Schäden' : 'r Schaden'}</span>` : ''}${f.weg ? '<br>vermutlich abgefahren: ' + zugl(f.weg) : ''}${f.eingeplant ? '<br>eingeplant: ' + zugl(f.eingeplant) : ''}<br>seit ${new Date(f.seit).toLocaleDateString('de-DE')} · ${esc(f.wer)}</div>${f.fremd && P.darf_fz ? `<button class="sm sec" data-x="${f.key}" style="margin-top:4px">Ändern</button>` : ''}</div>`;
  function leiste() {
    const b = $('#psel'), n = PL.sel.size; b.hidden = !n; if (!n) return; b.style.top = $('header.top').offsetHeight + 4 + 'px';
    const fs = [...PL.sel.values()], imPlan = selKeys().filter(k => P.fahrzeuge.some(f => f.key === k)), g = gruppe(fs[0].key), nurG = g && g.fz.length === n && fs.every(f => gruppe(f.key) === g), hier = fs[0].gleis && bloecke(auf(fs[0].gleis)).find(x => x.g === g && x.fs.length === n);
    b.innerHTML = `<b>${nurG ? 'Gruppe ' + esc(g.name) : n + ' ausgewählt'}</b> <span class="muted">${m0(lang(fs))} m · ${fs.slice(0, 3).map(f => nmr(f)).join(', ')}${n > 3 ? ' …' : ''}</span><span class="sp" style="flex:1"></span>
     <select id="pz" aria-label="Zielgleis" style="width:auto"><option value="">nach Gleis …</option>${P.gleise.filter(g => g.aktiv).map(g => `<option value="${esc(g.id)}">Gleis ${esc(g.name)}</option>`).join('')}</select>
     <select id="pe" aria-label="Seite" style="width:auto"><option value="links">links anstellen</option><option value="rechts">rechts anstellen</option></select>
     ${nurG && hier ? '<button class="sec" id="pdr">⇄ Gruppe drehen</button>' : ''}${imPlan.length ? '<button class="sec" id="pw">Vom Gleis nehmen</button>' : ''}${P.darf ? '<button class="sec" id="pfa">Farbe</button>' : ''}<button class="sec" id="px">Auswahl aufheben</button>`;
    $('#pe').value = PL.ende; $('#pe').onchange = e => { PL.ende = e.target.value; };
    $('#pz').onchange = e => { if (e.target.value) setzen(selKeys(), e.target.value); };
    if ($('#pfa')) $('#pfa').onclick = farbeDlg;
    if ($('#pdr')) $('#pdr').onclick = () => tu('reihenfolge', { gleis: hier.fs[0].gleis, fahrzeuge: bloecke(auf(hier.fs[0].gleis)).flatMap(x => { const k = x.fs.map(f => f.key); return x.g === g ? k.reverse() : k; }) }, 'Gruppe gedreht');
    if ($('#pw')) $('#pw').onclick = async () => { if (confirm(`${imPlan.length} ${imPlan.length > 1 ? 'Fahrzeuge' : 'Fahrzeug'} aus dem Plan nehmen?`)) await weg(imPlan, false); };
    $('#px').onclick = () => { PL.sel.clear(); draw(); };
  }
  function detail() {
    if ($('#pd').contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return; // beim Tippen nicht überschreiben
    const alt = $('#pst'), roll = alt && alt.dataset.gl === PL.akt ? alt.scrollLeft : 0, g = G(PL.akt), fs = auf(PL.akt), s = lang(fs), r = BG(PL.akt).ri, k = fs.filter(f => PL.sel.has(f.key)).length, un = fs.filter(f => !f.laenge).length;
    $('#pd').innerHTML = `<div class="row" style="margin-bottom:8px"><h2 style="margin:0">Gleis ${esc(g.name)}: ${fs.length} ${fs.length === 1 ? 'Fahrzeug' : 'Fahrzeuge'}, ${m0(s)} m belegt${g.laenge ? (s > g.laenge ? ` <span class="err">⚠ ${m0(s - g.laenge)} m zu viel</span>` : `, ${m0(g.laenge - s)} m frei`) : ''}</h2><span class="sp" style="flex:1"></span>
     ${P.darf_fz && fs.length ? `<button class="sec sm" id="pal">${k === fs.length ? 'Keine' : 'Alle'} auswählen</button><button class="sec sm" id="pli" ${k && k < fs.length ? '' : 'disabled'}>◀ Richtung ${r[0]}</button><button class="sec sm" id="pre" ${k && k < fs.length ? '' : 'disabled'}>Richtung ${r[1]} ▶</button><button class="sec sm" id="pum" ${fs.length > 1 ? '' : 'disabled'}>⇅ Reihung umkehren</button>` : ''}</div>
     ${un ? `<p class="muted">Bei ${un} ${un > 1 ? 'Fahrzeugen' : 'Fahrzeug'} fehlt die Länge in den Stammdaten, sie ist nicht mitgerechnet.</p>` : ''}
     <div class="muted">${g.aktiv ? `◀ ${r[0]} … ${r[1]} ▶` : 'Nicht zum Abstellen ausgewählt.'}</div>${fs.length ? streifen(g, fs) : ''}<div class="row" style="margin:6px 0;align-items:stretch">${fs.map(karte).join('') || '<span class="muted">Keine Fahrzeuge eingetragen.</span>'}</div>
     ${P.darf ? `<div class="row" style="align-items:flex-end"><div><label>Bezeichnung</label><input id="pbz" maxlength="20" value="${esc(g.name)}" style="width:140px"></div><div><label>Nutzlänge (m)</label><input id="pln" inputmode="decimal" value="${g.laenge == null ? '' : String(g.laenge).replace('.', ',')}" placeholder="unbekannt" style="width:110px"></div><button class="sec" id="pgl">Speichern</button></div>` : ''}`;
    if (fs.length) { $('#pst').scrollLeft = roll; if (P.darf_fz) $$('#pst .fz').forEach(ziehen); }
    if (P.darf) $('#pgl').onclick = () => { const t = $('#pln').value.trim(), l = num(t); if (t && l == null) return toast('Nutzlänge ist keine Zahl', true); tu('gleise/' + encodeURIComponent(g.id), { name: $('#pbz').value, laenge: l, aktiv: g.aktiv }, 'Gespeichert', 'PUT'); };
    if (!P.darf_fz || !fs.length) return;
    $('#pal').onclick = () => { fs.forEach(f => k === fs.length ? PL.sel.delete(f.key) : PL.sel.set(f.key, f)); draw(); };
    $('#pli').onclick = () => schieben(-1); $('#pre').onclick = () => schieben(1);
    $('#pum').onclick = () => tu('reihenfolge', { gleis: g.id, fahrzeuge: fs.map(f => f.key).reverse() }, 'Reihung umgekehrt');
  }
  function listen() {
    const ab = {}; P.fahrzeuge.filter(f => f.weg).forEach(f => (ab[f.weg.id + '|' + f.weg.titel] ||= []).push(f)); const a = Object.values(ab);
    $('#pweg').innerHTML = a.length && P.darf_fz ? `<div class="card"><h2>Vermutlich abgefahren</h2><p class="muted">Der Zug wurde abgeschlossen. Erst nach deiner Bestätigung verschwinden die Fahrzeuge aus dem Plan.</p>${a.map((fs, i) => `<div class="res" data-i="${i}"><div class="row"><b>${zugl(fs[0].weg)}</b><span class="muted">${fs.length} ${fs.length > 1 ? 'Fahrzeuge' : 'Fahrzeug'} · Gleis ${[...new Set(fs.map(f => esc(G(f.gleis).name)))].join(', ')}</span><span class="sp" style="flex:1"></span><button class="sm ab">Abgefahren</button><button class="sm sec sn">Steht noch</button></div><div class="muted">${fs.map(f => nmr(f)).join(', ')}</div></div>`).join('')}</div>` : '';
    $$('#pweg .res').forEach(x => { const ks = a[+x.dataset.i].map(f => f.key); $('.ab', x).onclick = () => weg(ks, true); $('.sn', x).onclick = () => tu('steht-noch', { fahrzeuge: ks }, 'Bleibt im Plan'); });
    const vg = {}; P.vorschlaege.forEach(v => (vg[v.zug_id + '|' + v.datum + v.uhrzeit + v.gleis] ||= []).push(v)); const v = Object.values(vg).sort((x, y) => (y[0].datum + y[0].uhrzeit).localeCompare(x[0].datum + x[0].uhrzeit));
    $('#pvor').innerHTML = P.darf_fz ? `<div class="card"><h2>Aus Meldezetteln, noch nicht übernommen</h2><p class="muted">Letzte Abstellung laut Meldezettel mit Betriebsstelle Göppingen (oder TGO).</p>${v.slice(0, 30).map((fs, i) => { const e = fs[0], z = e.ziel && G(e.ziel); return `<div class="res" data-i="${i}"><div class="row"><b>${zugl(e.zug.id ? e.zug : { titel: 'Meldezettel' })}</b><span class="muted">${deTag(e.datum)} ${esc(e.uhrzeit)} · ${e.gleis ? 'Gleis laut Zettel: ' + esc(e.gleis) : 'kein Gleis angegeben'} · ${fs.length} ${fs.length > 1 ? 'Fahrzeuge' : 'Fahrzeug'}, ${m0(lang(fs))} m</span><span class="sp" style="flex:1"></span>${z && z.aktiv ? `<button class="sm uz">Auf Gleis ${esc(z.name)}</button>` : ''}<button class="sm sec uw">Auswählen</button><button class="sm sec ua">Ausblenden</button></div><div class="muted">${fs.map(f => nmr(f) + (f.steht ? ` (im Plan auf Gleis ${esc(G(f.steht).name)})` : '')).join(', ')}</div></div>`; }).join('') || '<p class="muted">Nichts offen.</p>'}${v.length > 30 ? `<p class="muted">30 von ${v.length} Meldezetteln angezeigt.</p>` : ''}</div>` : '';
    $$('#pvor .res').forEach(x => { const fs = v[+x.dataset.i], ks = fs.map(f => f.key); if ($('.uz', x)) $('.uz', x).onclick = () => setzen(ks, fs[0].ziel); $('.uw', x).onclick = () => { fs.forEach(f => PL.sel.set(f.key, P.fahrzeuge.find(y => y.key === f.key) || { key: f.key, nummer: f.nummer, gattung: f.gattung, laenge: f.laenge, lok: f.lok })); draw(); }; $('.ua', x).onclick = () => { if (confirm('Vorschlag ausblenden? Die Fahrzeuge werden nicht in den Plan eingetragen.')) tu('vorschlag-ausblenden', { fahrzeuge: ks }, 'Ausgeblendet'); }; });
  }
  // ---- Suche: hebt im Plan hervor und findet Fahrzeuge aus der Datenbank ----
  let sq = 0, LK = null;
  const suche = () => run(async () => {
    const my = ++sq, s = PL.q.trim(); if (s.length < 2) { treffer = []; return trefferListe(); }
    const ws = await api('/wagons?search=' + encodeURIComponent(s)); LK ||= await api('/locos'); if (my !== sq || !da()) return;
    const qd = digits(s), ql = s.toLowerCase();
    treffer = [...LK.filter(l => (qd && l.nummer.includes(qd)) || (l.name || '').toLowerCase().includes(ql)).map(l => ({ key: 'l' + l.id, nummer: l.nummer, gattung: l.name || 'Lok', laenge: l.laenge, lok: true })), ...ws.map(w => ({ key: 'w' + w.id, nummer: w.nummer, gattung: w.gattung, laenge: +w.laenge }))];
    trefferListe();
  });
  function trefferListe() {
    if (!P) return; const s = PL.q.trim(); if (s.length < 2) { $('#ptr').innerHTML = ''; return; }
    const im = new Map(P.fahrzeuge.map(f => [f.key, f])), t = [...P.fahrzeuge.filter(f => f.fremd && ((digits(s) && digits(f.nummer).includes(digits(s))) || f.nummer.toLowerCase().includes(s.toLowerCase()))), ...P.gruppen.filter(g => g.name.toLowerCase().includes(s.toLowerCase())).map(g => g.fz[0]), ...treffer].filter((f, i, a) => { const g = gruppe(f.key); return a.findIndex(x => x.key === f.key || (g && gruppe(x.key) === g)) === i; }).sort((a, b) => im.has(b.key) - im.has(a.key));
    $('#ptr').innerHTML = `<div class="card">${t.slice(0, 12).map(f => { const g = gruppe(f.key), p = im.get(f.key) || (g && g.fz.map(x => im.get(x.key)).find(Boolean)); return `<div class="row" style="padding:3px 0"><span>${g ? `<span class="badge">Gruppe</span> <b>${esc(g.name)}</b> ${g.fz.length} Fahrzeuge, mit ` : ''}${f.lok ? '<span class="badge">Lok</span> ' : ''}<b>${nmr(f)}</b> ${esc(f.gattung || '')}</span>${p ? `<button class="sm sec th" data-k="${f.key}">Gleis ${esc(G(p.gleis).name)}</button>` : '<span class="muted">nicht im Plan</span>'}${P.darf_fz ? `<button class="sm tw" data-k="${f.key}">${PL.sel.has(f.key) ? 'Abwählen' : 'Auswählen'}</button>` : ''}</div>`; }).join('') || '<span class="muted">Kein Fahrzeug gefunden.</span>'}${P.darf_fz && t.length < 3 ? '<p style="margin:6px 0 0"><button class="sm sec" id="pfr">Als fremdes Fahrzeug eintragen</button></p>' : ''}${t.length > 12 ? `<p class="muted">12 von ${t.length} Treffern angezeigt, bitte genauer suchen.</p>` : ''}</div>`;
    if ($('#pfr')) $('#pfr').onclick = () => fremdDlg(null, s);
    $$('#ptr .th').forEach(b => b.onclick = () => { PL.akt = (im.get(b.dataset.k) || glieder({ key: b.dataset.k }).find(f => f.gleis)).gleis; draw(); });
    $$('#ptr .tw').forEach(b => b.onclick = () => { waehlen(im.get(b.dataset.k) || t.find(f => f.key === b.dataset.k)); draw(); });
  }
  let st; $('#pq').value = PL.q; $('#pq').oninput = e => { PL.q = e.target.value; draw(); clearTimeout(st); st = setTimeout(suche, 250); };
  // ---- Verlauf ----
  let vs = 0, vt; const verlauf = () => run(async () => {
    const my = ++vs, r = await api('/abstellplan/verlauf?search=' + encodeURIComponent($('#pvq').value)); if (my !== vs || !da()) return;
    $('#pvl').innerHTML = r.length ? `<div class="tablew"><table><tr><th>Wann</th><th>Wer</th><th>Was</th></tr>${r.map(l => `<tr><td>${new Date(l.am).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })}</td><td>${esc(l.wer)}</td><td style="white-space:normal;min-width:260px">${esc(l.text)}</td></tr>`).join('')}</table></div>${r.length === 100 ? '<p class="muted">Die letzten 100 Einträge.</p>' : ''}` : '<p class="muted">Keine Einträge.</p>';
  });
  $('#pv').ontoggle = () => { if ($('#pv').open) verlauf(); }; $('#pvq').oninput = () => { clearTimeout(vt); vt = setTimeout(verlauf, 250); };
  // ---- Klicks im Plan und auf Karten ----
  const klick = e => {
    if (!P || e.target.closest('a')) return;
    const x = e.target.closest('[data-x]'); if (x) return fremdDlg(P.fahrzeuge.find(f => f.key === x.dataset.x));
    const w = e.target.closest('[data-w]'), f = e.target.closest('[data-f]'), gl = e.target.closest('[data-g]');
    if (w && !PL.wahl) return weicheDlg(w.dataset.w);
    if (gl && PL.wahl) { const g = G(gl.dataset.g); return void tu('gleise/' + encodeURIComponent(g.id), { name: g.name, laenge: g.laenge, aktiv: !g.aktiv }, null, 'PUT'); }
    const hier = gl ? auf(gl.dataset.g).filter(x => PL.sel.has(x.key)).length : 0;
    if (gl && (f ? PL.sel.size && !hier : hier < PL.sel.size)) return void setzen(selKeys(), gl.dataset.g); // Auswahl von woanders: Gleis ist das Ziel
    if (f) { const x = P.fahrzeuge.find(y => y.key === f.dataset.f); if (!x) return; PL.akt = x.gleis; waehlen(x); return draw(); }
    if (gl) { PL.akt = gl.dataset.g; draw(); }
  };
  const taste = e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-w],[data-f]')) { e.preventDefault(); klick(e); } };
  for (const s of ['#ps', '#pd']) { $(s).onclick = klick; $(s).onkeydown = taste; }

  await run(load); if (PL.q) suche();
  // Änderungen anderer regelmäßig nachladen, solange die Seite offen und sichtbar ist
  const svg = $('#ps'), uhr = setInterval(() => { if (!svg.isConnected) return clearInterval(uhr); if (!document.hidden && $('#modal').hidden) load().catch(() => {}); }, 30000);
}
