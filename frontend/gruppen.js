'use strict';
// ================= Feste Gruppen: fest gekuppelte Fahrzeuge, z. B. Maschinen aus mehreren Wagen =================
const glText = f => `${f.lok ? '<span class="badge">Lok</span> ' : ''}<b>${fmtN(f.nummer)}</b> ${esc(f.gattung || '')}${f.schaeden ? ` <span class="badge red">⚠ ${f.schaeden}</span>` : ''}`;
const glSumme = fz => `${fz.length} Fahrzeuge · ${fmtDe(fz.reduce((s, f) => s + (f.laenge || 0), 0))} m · ${fmtDe(fz.reduce((s, f) => s + (f.gewicht || 0), 0))} t leer`;

async function gruppenView(app) {
  app.innerHTML = layout('wagen', `<a href="#/wagen">← Alle Wagen</a><h1>Gruppen</h1><p class="muted">Fest gekuppelte Fahrzeuge, z. B. Maschinen. In Zügen und im Abstellplan bleiben sie immer zusammen.</p><p><button id="new">+ Neue Gruppe</button></p><div id="gl"></div>`);
  const gs = await run(() => api('/gruppen')); if (!gs || !$('#gl')) return;
  $('#gl').innerHTML = gs.map(g => `<div class="card" data-id="${g.id}"><div class="row"><h2 style="margin:0">${esc(g.name)}</h2><span class="muted">${glSumme(g.fz)}</span><span class="sp" style="flex:1"></span>${darfSchreiben() ? '<button class="sec sm ga">Ändern</button><button class="sec sm gx">Gruppe auflösen</button>' : ''}</div>${g.fz.length < 2 ? '<div class="warn">Weniger als 2 Fahrzeuge, die Gruppe wird nicht verwendet.</div>' : ''}<ol style="margin:8px 0 0">${g.fz.map(f => `<li>${glText(f)}</li>`).join('')}</ol></div>`).join('') || '<p class="muted">Noch keine Gruppen angelegt.</p>';
  $('#new').onclick = () => gruppeDialog(null, gs, () => gruppenView(app));
  $$('#gl .card').forEach(k => {
    const g = gs.find(x => x.id === +k.dataset.id);
    if ($('.ga', k)) $('.ga', k).onclick = () => gruppeDialog(g, gs, () => gruppenView(app));
    if ($('.gx', k)) $('.gx', k).onclick = () => { if (confirm(`Gruppe ${g.name} auflösen? Die Fahrzeuge bleiben in der Datenbank, bestehende Züge ändern sich nicht.`)) run(async () => { await api('/gruppen/' + g.id, { method: 'DELETE' }); toast('Gruppe aufgelöst'); gruppenView(app); }); };
  });
}

function gruppeDialog(g, alle, done) {
  let fz = g ? [...g.fz] : [], loks = null, t, sq = 0; const belegt = new Map(alle.filter(x => x !== g).flatMap(x => x.fz.map(f => [f.key, x.name])));
  const d = modal(`<h2>${g ? 'Gruppe ändern' : 'Neue Gruppe'}</h2><label>Name</label><input id="gn" maxlength="60" value="${esc(g ? g.name : '')}" placeholder="z. B. Stopfmaschine 1">
   <h2 style="margin-top:14px">Fahrzeuge in fester Reihenfolge</h2><div id="gf"></div><label style="margin-top:10px">Wagen oder Lok hinzufügen</label><input id="gq" type="search" placeholder="Nummer, Gattung oder Lokname"><div id="gt"></div>
   <p class="row"><button id="gs">Speichern</button><button class="sec" id="gz">Abbrechen</button></p>`);
  const zeig = () => {
    $('#gf', d).innerHTML = fz.map((f, i) => `<div class="glied"><span>${i + 1}.</span><span>${glText(f)}</span><span style="flex:1"></span><button class="sm sec" data-i="${i}" data-a="-1" aria-label="nach oben">↑</button><button class="sm sec" data-i="${i}" data-a="1" aria-label="nach unten">↓</button><button class="sm sec" data-i="${i}" data-a="0" aria-label="entfernen">✕</button></div>`).join('') + (fz.length ? `<p class="muted">${glSumme(fz)}</p>` : '<p class="muted">Noch keine Fahrzeuge. Mindestens 2 hinzufügen.</p>');
    $$('#gf button', d).forEach(b => b.onclick = () => { const i = +b.dataset.i, um = +b.dataset.a; if (!um) fz.splice(i, 1); else if (fz[i + um]) [fz[i], fz[i + um]] = [fz[i + um], fz[i]]; zeig(); });
  };
  const suche = () => run(async () => {
    const my = ++sq, s = $('#gq', d).value.trim(), z = digits(s), k = s.toLowerCase(); if (s.length < 2) { $('#gt', d).innerHTML = ''; return; }
    const ws = await api('/wagons?search=' + encodeURIComponent(s)); loks ||= await api('/locos'); if (my !== sq || !$('#gt', d)) return;
    const r = [...loks.filter(l => (z && l.nummer.includes(z)) || (l.name || '').toLowerCase().includes(k)).map(l => ({ key: 'l' + l.id, id: l.id, lok: true, nummer: l.nummer, gattung: l.name || 'Lok', laenge: +l.laenge, gewicht: +l.gewicht })),
      ...ws.map(w => ({ key: 'w' + w.id, id: w.id, lok: false, nummer: w.nummer, gattung: w.gattung, laenge: +w.laenge, gewicht: +w.eigengewicht, schaeden: w.offene_schaeden }))].filter(f => !fz.some(x => x.key === f.key)).slice(0, 10);
    $('#gt', d).innerHTML = r.map((f, i) => `<div class="glied">${belegt.has(f.key) ? '' : `<button class="sm" data-i="${i}">Hinzufügen</button>`}<span>${glText(f)}</span>${belegt.has(f.key) ? `<span class="muted">gehört zu ${esc(belegt.get(f.key))}</span>` : ''}</div>`).join('') || '<p class="muted">Nicht gefunden. Neue Fahrzeuge zuerst unter „Wagen“ oder „Loks“ anlegen.</p>';
    $$('#gt button', d).forEach(b => b.onclick = () => { fz.push(r[+b.dataset.i]); zeig(); suche(); });
  });
  $('#gq', d).oninput = () => { clearTimeout(t); t = setTimeout(suche, 250); };
  $('#gz', d).onclick = closeModal; zeig(); if (!g) $('#gn', d).focus();
  $('#gs', d).onclick = () => run(async () => { await api('/gruppen' + (g ? '/' + g.id : ''), { method: g ? 'PUT' : 'POST', body: { name: $('#gn', d).value, fahrzeuge: fz.map(f => f.key) } }); closeModal(); toast('Gruppe gespeichert'); done(); });
}
