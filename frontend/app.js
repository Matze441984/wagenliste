'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = v => { if (v === '' || v == null) return null; const n = parseFloat(String(v).replace(',', '.')); return isNaN(n) ? null : n; };
const fmtDe = (x, d = 1) => x == null ? '' : Number(x).toFixed(d).replace('.', ',');
let ME = null, CAT = null;
const ROLLEN = { user: 'Benutzer', wagenmeister: 'Wagenmeister', dispo: 'Dispo', admin: 'Admin' };
const darfSchreiben = () => ME.role !== 'dispo', istWM = () => ME.role === 'admin' || ME.role === 'wagenmeister', istDispo = () => ME.role === 'admin' || ME.role === 'dispo', siehtAlle = () => ME.role === 'admin' || ME.role === 'dispo' || ME.alle_listen;

if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});

function toast(msg, err) { const t = $('#toast'); t.textContent = msg; t.className = err ? 'e' : ''; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, err ? 5000 : 2200); }

async function api(path, o = {}) {
  let r;
  try {
    r = await fetch('/api' + path, { method: o.method || 'GET', headers: o.body ? { 'Content-Type': 'application/json' } : {}, body: o.body ? JSON.stringify(o.body) : undefined, credentials: 'same-origin' });
  } catch { throw new Error('Keine Verbindung zum Server (offline?)'); }
  if (r.status === 401 && path !== '/login') { ME = null; render(); throw new Error('Nicht angemeldet'); }
  if (!r.ok) {
    let m = r.statusText;
    try { const j = await r.json(); m = typeof j.detail === 'string' ? j.detail : (j.detail || []).map(e => (e.loc || []).slice(-1) + ': ' + e.msg).join('; '); } catch {}
    throw new Error(m);
  }
  return r.json();
}
const run = async f => { try { return await f(); } catch (e) { toast(e.message, true); } };

// ---- UIC-Prüfziffer ----
const digits = s => String(s || '').replace(/\D/g, '');
function checkOk(n) {
  const d = digits(n); if (d.length !== 12) return false;
  let s = 0; for (let i = 0; i < 11; i++) { const p = +d[i] * (i % 2 === 0 ? 2 : 1); s += p > 9 ? p - 9 : p; }
  return (10 - s % 10) % 10 === +d[11];
}
const fmtN = n => { const d = digits(n); return d.length === 12 ? `${d.slice(0, 2)} ${d.slice(2, 4)} ${d.slice(4, 8)} ${d.slice(8, 11)}-${d[11]}` : n; };

// ---- Modal ----
function modal(html, wide) { const m = $('#modal'); m.innerHTML = `<div class="dlg ${wide ? 'wide' : ''}">${html}</div>`; m.hidden = false; m.onclick = e => { if (e.target === m) closeModal(); }; return m.firstChild; }
function closeModal() { const m = $('#modal'); m.hidden = true; m.innerHTML = ''; }

// ---- Router ----
const route = () => (location.hash.slice(1) || '/start').split('?')[0].split('/').filter(Boolean);
window.addEventListener('hashchange', render);
async function boot() { try { ME = await api('/me'); } catch { ME = null; } render(); }

function layout(active, body) {
  const t = (k, l) => `<a href="#/${k}" class="${active === k ? 'on' : ''}">${l}</a>`;
  return `<header class="top"><b>🚂 Wagenliste</b>${t('start', 'Start')}${t('zuege', 'Züge')}${istDispo() ? t('dispo', 'Dispo') : ''}${t('abstellplan', 'Abstellplan')}${t('wagen', 'Wagen')}${t('loks', 'Loks')}${istWM() ? t('schaeden', 'Schäden') : ''}${t('schaden', 'Schadcodes')}${ME.role === 'admin' ? t('benutzer', 'Benutzer') : ''}<span class="sp"></span><a href="/Bedienungsanleitung.pdf" target="_blank" rel="noopener" title="Bedienungsanleitung (PDF)">Hilfe</a>${t('konto', esc(ME.name))}</header><main>${body}</main>`;
}

function render() {
  closeModal();
  const app = $('#app');
  if (!ME) return loginView(app);
  const [a, id] = route();
  if (a === 'zug' && id) return trainView(app, +id);
  const views = { start: startView, dispo: dispoView, abstellplan: planView, zuege: trainsView, wagen: wagonsView, gruppen: gruppenView, loks: locosView, schaden: damageSearchView, schaeden: damagesView, benutzer: usersView, konto: accountView, tabelle: tabelleView };
  (views[a] || startView)(app);
}

// ================= Login =================
function loginView(app) {
  app.innerHTML = `<form class="card login" id="lf"><h1>Anmelden</h1><label>Benutzername</label><input name="u" autocomplete="username" autocapitalize="off" required><label style="margin-top:8px">Passwort</label><input name="p" type="password" autocomplete="current-password" required><p><button>Anmelden</button></p></form>`;
  $('#lf').onsubmit = e => { e.preventDefault(); run(async () => { ME = await api('/login', { method: 'POST', body: { username: e.target.u.value, password: e.target.p.value } }); location.hash = '#/start'; render(); }); };
}

// ================= Konto =================
async function accountView(app) {
  app.innerHTML = layout('konto', `<h1>Konto</h1><div class="card"><h2>Name auf den Vordrucken</h2><div class="row"><input id="nm" value="${esc(ME.name)}" style="max-width:300px"><button id="nms">Speichern</button></div></div>
  <div class="card"><h2>Passwort ändern</h2><div class="grid" style="max-width:520px"><div><label>Altes Passwort</label><input id="po" type="password" autocomplete="current-password"></div><div><label>Neues Passwort (min. 8 Zeichen)</label><input id="pn" type="password" autocomplete="new-password"></div></div><p><button id="pws">Ändern</button></p></div>
  <div class="card"><h2>Darstellung</h2><select id="ds" style="max-width:300px">${[['auto', 'Automatisch (wie das Gerät)'], ['hell', 'Hell'], ['dunkel', 'Dunkel']].map(([k, l]) => `<option value="${k}" ${design.get() === k ? 'selected' : ''}>${l}</option>`).join('')}</select><p class="muted">Gilt nur für dieses Gerät. PDFs und Katalogseiten bleiben hell.</p></div>
  <button class="sec" id="lo">Abmelden</button>`);
  $('#ds').onchange = e => design.set(e.target.value);
  $('#nms').onclick = () => run(async () => { await api('/me', { method: 'PUT', body: { name: $('#nm').value } }); ME.name = $('#nm').value.trim(); toast('Gespeichert'); render(); });
  $('#pws').onclick = () => run(async () => { await api('/me/password', { method: 'POST', body: { old: $('#po').value, new: $('#pn').value } }); toast('Passwort geändert'); $('#po').value = $('#pn').value = ''; });
  $('#lo').onclick = () => run(async () => { await api('/logout', { method: 'POST' }); ME = null; render(); });
}

// ================= Benutzer =================
async function usersView(app) {
  if (ME.role !== 'admin') { location.hash = '#/zuege'; return; }
  const us = await api('/users');
  app.innerHTML = layout('benutzer', `<h1>Benutzer</h1><div class="card tablew"><table><tr><th>Benutzername</th><th>Name</th><th>Rolle</th><th>Alle Wagenlisten sehen</th><th>Aktiv</th><th>Neues Passwort</th><th></th></tr>
  ${us.map(u => `<tr data-id="${u.id}"><td>${esc(u.username)}</td><td><input class="n" value="${esc(u.name)}"></td><td><select class="r">${Object.entries(ROLLEN).map(([k, l]) => `<option value="${k}" ${u.role === k ? 'selected' : ''}>${l}</option>`).join('')}</select></td><td><input type="checkbox" class="al" ${u.alle_listen ? 'checked' : ''}></td><td><input type="checkbox" class="a" ${u.active ? 'checked' : ''}></td><td><input class="p" type="password" placeholder="leer = unverändert" autocomplete="new-password"></td><td><button class="sm sv">Speichern</button></td></tr>`).join('')}</table></div>
  <div class="card"><h2>Neuer Benutzer</h2><div class="grid"><div><label>Benutzername</label><input id="nu" autocapitalize="off"></div><div><label>Name (Druckschrift)</label><input id="nn"></div><div><label>Passwort (min. 8)</label><input id="np" type="password" autocomplete="new-password"></div><div><label>Rolle</label><select id="nr">${Object.entries(ROLLEN).map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select></div><div><label><input type="checkbox" id="nal"> Alle Wagenlisten sehen</label></div></div><p class="muted">Admin und Dispo sehen immer alle Wagenlisten. Benutzer und Wagenmeister sehen ohne das Häkchen nur ihre eigenen. Bearbeiten darf nur der Ersteller oder ein Admin.</p><p><button id="add">Anlegen</button></p></div>`);
  $$('.sv').forEach(b => b.onclick = () => { const tr = b.closest('tr'); run(async () => { await api('/users/' + tr.dataset.id, { method: 'PUT', body: { name: $('.n', tr).value, role: $('.r', tr).value, active: $('.a', tr).checked, alle_listen: $('.al', tr).checked, password: $('.p', tr).value || null } }); toast('Gespeichert'); }); });
  $('#add').onclick = () => run(async () => { await api('/users', { method: 'POST', body: { username: $('#nu').value, name: $('#nn').value || $('#nu').value, password: $('#np').value, role: $('#nr').value, alle_listen: $('#nal').checked } }); toast('Angelegt'); render(); });
}

// ================= Wagen =================
const BREMS = { fest: 'fest', lastwechsel: 'Lastwechsel', automatisch: 'automatisch' };
async function wagonsView(app) {
  app.innerHTML = layout('wagen', `<h1>Wagen</h1><div class="row" style="margin-bottom:10px"><input id="q" placeholder="Nummer oder Gattung suchen" style="max-width:320px"><button id="new">+ Neuer Wagen</button><a class="btn sec" href="#/gruppen">Gruppen</a>${ME.role === 'admin' ? '<a class="btn sec" href="/api/admin/wagons.csv" download="wagen.csv">CSV exportieren</a><button class="sec" id="imp">CSV importieren</button><button class="sec" id="tabv">Tabellenansicht</button><input type="file" id="impf" accept=".csv,text/csv,text/plain" hidden>' : ''}</div><div class="card tablew" id="lst"></div>`);
  const load = () => run(async () => {
    const s = encodeURIComponent($('#q').value), [ws, gr] = await Promise.all([api('/wagons?search=' + s), api('/gruppen')]), ing = new Map(gr.flatMap(g => g.fz.map(f => [f.key, g.name])));
    const total = ws.length >= 500 ? (await api('/wagons/count?search=' + s)).n : ws.length; // Server begrenzt: 500 bei Suche, sonst 2000
    if (!$('#lst')) return;
    $('#lst').innerHTML = (total > ws.length ? `<div class="warn">${ws.length} von ${total} Wagen angezeigt, bitte ${$('#q').value ? 'Suche eingrenzen' : 'Suche benutzen'}.</div>` : '') + (ws.length ? `<table><tr><th>Nummer</th><th>Gattung</th><th class="num">Achsen</th><th class="num">Eigen t</th><th>Bremse</th><th>Handbremse</th><th>Schäden</th></tr>${ws.map(w => `<tr class="click" data-id="${w.id}"><td>${fmtN(w.nummer)}${ing.has('w' + w.id) ? ` <span class="badge">${esc(ing.get('w' + w.id))}</span>` : ''}</td><td>${esc(w.gattung)}</td><td class="num">${w.achsen}</td><td class="num">${fmtDe(w.eigengewicht)}</td><td>${BREMS[w.bremsart]} ${esc(w.sohle || '')}</td><td>${hbArt(w) ? (hbArt(w) === 'boden' ? '(H)' : 'H') + (w.hb_kn ? ' ' + fmtDe(w.hb_kn) + ' kN' : '') : ''}</td><td>${w.offene_schaeden ? `<span class="badge red">${w.offene_schaeden} offen</span>` : ''}</td></tr>`).join('')}</table>` : '<p class="muted">Keine Wagen gefunden.</p>');
    $$('#lst tr.click').forEach(tr => tr.onclick = () => wagonDialog(+tr.dataset.id, load));
  });
  let t; $('#q').oninput = () => { clearTimeout(t); t = setTimeout(load, 250); };
  $('#new').onclick = () => wagonDialog(null, load);
  if ($('#imp')) {
    $('#imp').onclick = () => $('#impf').click();
    $('#tabv').onclick = () => run(() => openTable('db'));
    $('#impf').onchange = async ev => {
      const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
      const buf = await f.arrayBuffer(); let text;
      try { text = new TextDecoder('utf-8', { fatal: true }).decode(buf); } catch { text = new TextDecoder('windows-1252').decode(buf); }
      run(() => openTable('csv', text));
    };
  }
  load();
}

// Dispo: darf neu anlegen, vorhandene Wagen und Loks nur ansehen
function nurLesen(el) {
  if (darfSchreiben()) return;
  $$('input,select', el).forEach(i => i.disabled = true);
  $$('#sv,#rm,#da,#dt,#dc,.tg,a[href^="#/schaden"]', el).forEach(x => x.remove());
  $('#cl', el).textContent = 'Schließen';
}
const lokAsWagon = l => l && ({ id: l.id, nummer: l.nummer, gattung: 'Lok', achsen: l.achsen || 0, eigengewicht: l.gewicht, bremsart: 'fest', hb_art: (l.hb_art ?? (l.hb_kn ? 'hand' : '')) === 'hand' ? 'buehne' : '', offene_schaeden: 0, lok: true });
const hbArt = w => (w ? (w.hb_art ?? (w.hb_boden ? 'boden' : (w.hb_kn ? 'buehne' : ''))) : '');
const wv = (w, k, d = '') => (w && w[k] != null ? w[k] : d);
// useExisting(w): Aktion, wenn die eingegebene Nummer schon erfasst ist (Zugansicht); ohne Angabe wird der vorhandene Wagen geöffnet
async function wagonDialog(id, done, startNr, useExisting, useText) {
  const w = id ? await api('/wagons/' + id).catch(e => { toast(e.message, true); }) : null;
  if (id && !w) return;
  const dm = id ? await api(`/wagons/${id}/damages`) : [];
  const el = modal(`<h2>${id ? 'Wagen ' + fmtN(w.nummer) : 'Neuer Wagen'}</h2>
  <div class="grid">
   <div><label>Wagennummer (12 Ziffern)</label><input id="f_nummer" inputmode="numeric" value="${esc(wv(w, 'nummer', startNr || ''))}"><div id="chk" class="muted"></div><div id="dup"></div></div>
   <div><label>Gattungsbuchstaben</label><input id="f_gattung" value="${esc(wv(w, 'gattung'))}"></div>
   <div><label>Achsen</label><input id="f_achsen" inputmode="numeric" value="${esc(wv(w, 'achsen'))}"></div>
   <div><label>Länge über Puffer (m)</label><input id="f_laenge" inputmode="decimal" value="${esc(wv(w, 'laenge'))}"></div>
   <div><label>Leergewicht / Eigengewicht (t)</label><input id="f_eigengewicht" inputmode="decimal" value="${esc(wv(w, 'eigengewicht'))}"></div>
   <div><label>Höchstgeschwindigkeit (km/h)</label><input id="f_vmax" inputmode="numeric" value="${esc(wv(w, 'vmax'))}"></div>
   <div><label>Bremsart</label><select id="f_bremsart">${Object.entries(BREMS).map(([k, l]) => `<option value="${k}" ${wv(w, 'bremsart', 'fest') === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
   <div class="b b-fest"><label>Bremsgewicht (t)</label><input id="f_bw_fest" inputmode="decimal" value="${esc(wv(w, 'bw_fest'))}"></div>
   <div class="b b-lastwechsel"><label>Bremsgewicht leer (t)</label><input id="f_bw_leer" inputmode="decimal" value="${esc(wv(w, 'bw_leer'))}"></div>
   <div class="b b-lastwechsel"><label>Bremsgewicht beladen (t)</label><input id="f_bw_beladen" inputmode="decimal" value="${esc(wv(w, 'bw_beladen'))}"></div>
   <div class="b b-lastwechsel"><label>Umstellgewicht (t)</label><input id="f_umstellgewicht" inputmode="decimal" value="${esc(wv(w, 'umstellgewicht'))}"></div>
   <div class="b b-automatisch"><label>Maximales Bremsgewicht (t)</label><input id="f_bw_max" inputmode="decimal" value="${esc(wv(w, 'bw_max'))}"></div>
   <div><label>Bremssohle</label><select id="f_sohle">${[['', '–'], ['LL', 'LL'], ['K', 'K'], ['GG', 'Grauguss']].map(([k, l]) => `<option value="${k}" ${wv(w, 'sohle') === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
   <div><label>Handbremse</label><select id="f_hb_art">${[['', 'keine'], ['boden', 'bodenbedienbar → (H)'], ['buehne', 'bühnenbedient → H']].map(([k, l]) => `<option value="${k}" ${hbArt(w) === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
   <div class="hbk"><label>Festhaltekraft Handbremse (kN)</label><input id="f_hb_kn" inputmode="decimal" value="${esc(wv(w, 'hb_kn'))}"></div>
   <div><label><input type="checkbox" id="f_scheibe" ${w?.scheibe ? 'checked' : ''}> Scheibenbremse (D)</label><label><input type="checkbox" id="f_einloesig" ${w?.einloesig ? 'checked' : ''}> einlösige Bremse</label></div>
   <div style="grid-column:1/-1"><label>Bemerkung</label><input id="f_bemerkung" value="${esc(wv(w, 'bemerkung'))}"></div>
  </div>
  <p class="muted">Handbremse bühnenbedient → ohne Klammern „H“ auf der Wagenliste, bodenbedienbar → „(H)“.</p>
  <div class="row"><button id="sv">Speichern</button><button class="sec" id="cl">Abbrechen</button>${id && ME.role === 'admin' ? '<button class="red" id="rm">Löschen</button>' : ''}</div>
  ${id ? `<hr><h2>Schäden</h2><div id="dm"></div><div class="row" style="margin-top:8px"><input id="dt" placeholder="Kurznotiz zum Schaden" style="flex:1;min-width:200px"><input id="dc" placeholder="Code (optional)" style="max-width:130px"><button id="da">Notieren</button><a class="btn sec" href="#/schaden?wagen=${id}">Schadcode suchen</a></div>` : '<p class="muted">Schäden lassen sich nach dem Speichern notieren.</p>'}`);
  const upd = () => { $$('.b', el).forEach(d => d.hidden = !d.classList.contains('b-' + $('#f_bremsart').value)); $('.hbk', el).hidden = !$('#f_hb_art').value; const n = digits($('#f_nummer').value); $('#chk').innerHTML = n.length === 12 ? (checkOk(n) ? '<span class="ok">✓ Prüfziffer stimmt</span>' : '<span class="err">✗ Prüfziffer stimmt nicht</span>') : (n ? `<span class="muted">${n.length}/12 Ziffern</span>` : ''); };
  const dupCheck = async () => {
    const box = $('#dup', el), inp = $('#f_nummer', el), n = digits(inp.value); box.innerHTML = '';
    if (!checkOk(n) || (w && n === w.nummer)) return;
    let x; try { x = (await api('/wagons?search=' + n)).find(y => y.nummer === n); } catch { return; } // offline: beim Speichern prüft der Server
    if (!x || !el.isConnected || digits(inp.value) !== n) return;
    box.innerHTML = `<div class="warn">Wagen ist schon erfasst${id ? ' (anderer Wagen).' : `.<br><button class="sm" id="dupb" style="margin-top:6px">${useExisting ? useText || 'Vorhandenen Wagen in den Zug übernehmen' : 'Vorhandenen Wagen öffnen'}</button>`}</div>`;
    if (!id) $('#dupb', el).onclick = () => run(async () => { if (useExisting) { closeModal(); await useExisting(x); } else await wagonDialog(x.id, done); });
  };
  $('#f_bremsart').onchange = upd; $('#f_hb_art').onchange = upd; $('#f_nummer').oninput = () => { upd(); dupCheck(); }; upd(); dupCheck();
  const drawDm = () => { $('#dm').innerHTML = dm.length ? dm.map(d => `<div class="res" data-id="${d.id}"><span class="badge ${d.status === 'offen' ? 'red' : 'ok'}">${d.status}</span> ${d.code ? `<b>${esc(d.code)}</b> ` : ''}${esc(d.text)}<div class="muted">erfasst ${esc(d.created_by)} · ${new Date(d.created_at).toLocaleString('de-DE')}${d.fixed_by ? ` · behoben ${esc(d.fixed_by)} · ${new Date(d.fixed_at).toLocaleString('de-DE')}` : ''}</div><button class="sm sec tg">${d.status === 'offen' ? 'Als behoben markieren' : 'Wieder öffnen'}</button></div>`).join('') : '<p class="muted">Keine Schäden notiert.</p>'; $$('#dm .tg').forEach(b => b.onclick = () => { const d = dm.find(x => x.id == b.closest('.res').dataset.id); run(async () => { await api('/damages/' + d.id, { method: 'PUT', body: { status: d.status === 'offen' ? 'behoben' : 'offen' } }); dm.splice(0, dm.length, ...await api(`/wagons/${id}/damages`)); drawDm(); }); }); };
  if (id) { drawDm(); $('#da').onclick = () => run(async () => { await api(`/wagons/${id}/damages`, { method: 'POST', body: { text: $('#dt').value, code: $('#dc').value || null } }); dm.splice(0, dm.length, ...await api(`/wagons/${id}/damages`)); $('#dt').value = $('#dc').value = ''; drawDm(); }); }
  $('#cl').onclick = () => { closeModal(); done && done(); };
  if (id) nurLesen(el);
  if ($('#rm')) $('#rm').onclick = () => { if (confirm('Wagen wirklich löschen (inkl. Schäden)?')) run(async () => { await api('/wagons/' + id, { method: 'DELETE' }); closeModal(); done && done(); }); };
  if ($('#sv')) $('#sv').onclick = () => run(async () => {
    const g = k => $('#f_' + k).value;
    const b = { nummer: g('nummer'), gattung: g('gattung'), achsen: parseInt(g('achsen')), laenge: num(g('laenge')), eigengewicht: num(g('eigengewicht')), bremsart: g('bremsart'), bw_fest: num(g('bw_fest')), bw_leer: num(g('bw_leer')), bw_beladen: num(g('bw_beladen')), bw_max: num(g('bw_max')), umstellgewicht: num(g('umstellgewicht')), sohle: g('sohle'), scheibe: $('#f_scheibe').checked, hb_kn: num(g('hb_kn')), hb_art: $('#f_hb_art').value, hb_boden: $('#f_hb_art').value === 'boden', vmax: g('vmax') ? parseInt(g('vmax')) : null, einloesig: $('#f_einloesig').checked, bemerkung: g('bemerkung') };
    if (isNaN(b.achsen) || b.laenge == null || b.eigengewicht == null) throw new Error('Achsen, Länge und Leergewicht sind Pflicht');
    const r = id ? await api('/wagons/' + id, { method: 'PUT', body: b }) : await api('/wagons', { method: 'POST', body: b });
    toast('Gespeichert'); closeModal(); done && done(id ? id : r.id);
  });
}

// ================= Loks =================
async function locosView(app) {
  const ls = await api('/locos');
  app.innerHTML = layout('loks', `<h1>Loks</h1><p><button id="new">+ Neue Lok</button></p><div class="card tablew">${ls.length ? `<table><tr><th>Nummer</th><th>Name</th><th class="num">Gewicht t</th><th class="num">Achsen</th><th class="num">Länge m</th><th>Bremsgewichte</th><th>Sicherung</th></tr>${ls.map(l => `<tr class="click" data-id="${l.id}"><td>${fmtN(l.nummer)}</td><td>${esc(l.name || '')}</td><td class="num">${fmtDe(l.gewicht)}</td><td class="num">${l.achsen ?? ''}</td><td class="num">${fmtDe(l.laenge)}</td><td>${Object.entries(l.bw || {}).map(([k, v]) => `${esc(k)}: ${v} t`).join(' · ')}</td><td>${(l.hb_art ?? (l.hb_kn ? 'hand' : '')) === 'hand' ? 'H ' + (l.hb_kn ? fmtDe(l.hb_kn) + ' kN' : '') : (l.hb_art === 'feststell' ? 'Feststellbremse' : '')}</td></tr>`).join('')}</table>` : '<p class="muted">Noch keine Lok angelegt.</p>'}</div>`);
  $$('tr.click').forEach(tr => tr.onclick = () => locoDialog(ls.find(l => l.id == tr.dataset.id)));
  $('#new').onclick = () => locoDialog(null);
}
function locoDialog(l, done) { // done(id): statt die Seite neu zu zeichnen
  const bw = (l && l.bw) || {};
  const stellungen = ['G', 'P', 'R', 'P+Mg', 'R+Mg'];
  const el = modal(`<h2>${l ? 'Lok ' + (l.name ? esc(l.name) + ' · ' : '') + fmtN(l.nummer) : 'Neue Lok'}</h2><div class="grid">
   <div><label>Fahrzeugnummer (12 Ziffern)</label><input id="n" inputmode="numeric" value="${esc(l?.nummer)}"><div id="chk" class="muted"></div></div>
   <div><label>Name (optional)</label><input id="nm" value="${esc(l?.name)}" placeholder="z. B. DE 18 Lok 3"></div>
   <div><label>Gewicht (t)</label><input id="g" inputmode="decimal" value="${esc(l?.gewicht)}"></div>
   <div><label>Achsen</label><input id="a" inputmode="numeric" value="${esc(l?.achsen)}"></div>
   <div><label>Länge über Puffer (m)</label><input id="l" inputmode="decimal" value="${esc(l?.laenge)}"></div>
   ${stellungen.map(s => `<div><label>Bremsgewicht ${s} (t)</label><input class="bw" data-s="${s}" inputmode="decimal" value="${esc(bw[s])}"></div>`).join('')}
   <div><label>Bremse zum Sichern</label><select id="hba">${[['', 'keine'], ['hand', 'Handbremse (H, bühnenbedient)'], ['feststell', 'Feststellbremse']].map(([k, t]) => `<option value="${k}" ${(l?.hb_art ?? (l?.hb_kn ? 'hand' : '')) === k ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
   <div id="hk"><label>Festhaltekraft Handbremse (kN)</label><input id="h" inputmode="decimal" value="${esc(l?.hb_kn)}"></div>
   <div style="grid-column:1/-1"><label>Bemerkung</label><input id="b" value="${esc(l?.bemerkung)}"></div></div>
  <p class="row"><button id="sv">Speichern</button><button class="sec" id="cl">Abbrechen</button>${l && ME.role === 'admin' ? '<button class="red" id="rm">Löschen</button>' : ''}</p>`);
  const upd = () => { const n = digits($('#n').value); $('#chk').innerHTML = n.length === 12 ? (checkOk(n) ? '<span class="ok">✓ Prüfziffer stimmt</span>' : '<span class="err">✗ Prüfziffer stimmt nicht</span>') : (n ? `<span class="muted">${n.length}/12 Ziffern</span>` : ''); };
  $('#n').oninput = upd; upd();
  const hbu = () => { $('#hk').hidden = $('#hba').value !== 'hand'; }; $('#hba').onchange = hbu; hbu();
  $('#cl').onclick = closeModal; if (l) nurLesen(el);
  if ($('#rm')) $('#rm').onclick = () => { if (confirm('Lok löschen?')) run(async () => { await api('/locos/' + l.id, { method: 'DELETE' }); render(); }); };
  if ($('#sv')) $('#sv').onclick = () => run(async () => {
    const bwv = {}; $$('.bw', el).forEach(i => { const v = num(i.value); if (v != null) bwv[i.dataset.s] = v; });
    const b = { nummer: $('#n').value, gewicht: num($('#g').value), achsen: $('#a').value ? parseInt($('#a').value) : null, laenge: num($('#l').value), bw: bwv, hb_art: $('#hba').value, hb_kn: $('#hba').value === 'hand' ? num($('#h').value) : null, bemerkung: $('#b').value, name: $('#nm').value.trim() };
    if (b.gewicht == null) throw new Error('Gewicht fehlt');
    const r = l ? await api('/locos/' + l.id, { method: 'PUT', body: b }) : await api('/locos', { method: 'POST', body: b });
    toast('Gespeichert'); if (done) { closeModal(); done(l ? l.id : r.id); } else render();
  });
}

// ================= Schadcode-Suche =================
async function loadCat() {
  if (CAT) return CAT;
  const r = await fetch('/catalog/catalog.json'); const j = await r.json();
  const norm = s => String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ß/g, 'ss');
  j.forEach(o => o._s = norm([o.c, o.de, (o.b || []).join(' '), o.m].join(' ')));
  j.norm = norm; CAT = j; return j;
}
async function damageSearchView(app) {
  const params = new URLSearchParams((location.hash.split('?')[1]) || '');
  const wagon = params.get('wagen') ? +params.get('wagen') : null;
  app.innerHTML = layout('schaden', `<h1>Schadcodes (AVV Anlage 9, 1.1.2026)</h1>${wagon ? '<div class="warn">Wagen-Modus: „Am Wagen notieren“ trägt den Schaden direkt beim gewählten Wagen ein. <a href="#/wagen">Abbrechen</a></div>' : ''}<input id="q" placeholder="Stichwort oder Code, z. B. Radreifen riss, 1.3.6 oder Bremsklotz" autofocus><div id="res" style="margin-top:10px"></div>`);
  const cat = await run(loadCat); if (!cat) return;
  const draw = () => {
    const toks = cat.norm($('#q').value).split(/\s+/).filter(Boolean);
    if (!toks.length) { $('#res').innerHTML = '<p class="muted">Suchbegriffe eingeben (alle Begriffe müssen vorkommen). Funktioniert auch offline.</p>'; return; }
    const hits = cat.filter(o => toks.every(t => o._s.includes(t))).sort((a, b) => (a.c.startsWith(toks[0]) ? 0 : 1) - (b.c.startsWith(toks[0]) ? 0 : 1)).slice(0, 40);
    $('#res').innerHTML = hits.length ? hits.map(o => `<div class="res" data-c="${esc(o.c)}"><span class="code">${esc(o.c)}</span> ${o.k ? `<span class="badge">Fehlerklasse ${o.k}</span>` : ''}<div class="muted">${esc((o.b || []).join(' › '))}</div><div>${esc(o.de)}</div>${o.m ? `<div>Maßnahme: ${zettelChips(o.m)}</div>` : ''}<div class="row" style="margin-top:6px">${o.p ? `<button class="sm sec pg">Katalogseite</button>` : ''}<button class="sm sec fh">Ausfüllhilfe</button>${darfSchreiben() ? '<button class="sm nt">Am Wagen notieren</button>' : ''}</div></div>`).join('') + (hits.length === 40 ? '<p class="muted">Nur die ersten 40 Treffer – Suche eingrenzen.</p>' : '') : '<p>Keine Treffer.</p>';
    $$('#res .res').forEach(r => { const o = cat.find(x => x.c === r.dataset.c); const p = $('.pg', r); if (p) p.onclick = () => pageViewer(o); $('.fh', r).onclick = () => fillHelp(o, wagon); const nt = $('.nt', r); if (nt) nt.onclick = () => noteDamage(o, wagon); });
  };
  let t; $('#q').oninput = () => { clearTimeout(t); t = setTimeout(draw, 120); }; draw();
}
function zettelChips(m) { return esc(m).replace(/\b(R1|R2|K|M|U)\b/g, '<span class="chip">$1</span>'); }
function pageViewer(o) {
  modal(`<div class="row"><b>${esc(o.c)} – Katalogseite ${o.p}</b><span class="sp" style="flex:1"></span><button class="sec sm" id="cl">Schließen</button></div><p class="muted">Antippen zum Vergrößern / Verkleinern.</p><div class="view"><img id="im" src="/catalog/pages/${String(o.p).padStart(3, '0')}.jpg" alt="Katalogseite"></div>`, true);
  $('#im').onclick = e => e.target.classList.toggle('z'); $('#cl').onclick = closeModal;
}
async function noteDamage(o, wagonId) {
  const text = `${o.c} ${o.de}`;
  const pick = async id => { await api(`/wagons/${id}/damages`, { method: 'POST', body: { text, code: o.c } }); toast('Schaden notiert'); };
  if (wagonId) return run(() => pick(wagonId));
  modal(`<h2>Schaden ${esc(o.c)} am Wagen notieren</h2><p class="muted">${esc(o.de)}</p><input id="q" placeholder="Wagennummer suchen"><div id="l"></div><p><button class="sec" id="cl">Abbrechen</button></p>`);
  $('#cl').onclick = closeModal;
  let t; $('#q').oninput = () => { clearTimeout(t); t = setTimeout(() => run(async () => { const ws = await api('/wagons?search=' + encodeURIComponent($('#q').value)); $('#l').innerHTML = ws.slice(0, 15).map(w => `<div class="res"><button class="sm ch" data-id="${w.id}">wählen</button> ${fmtN(w.nummer)} ${esc(w.gattung)}</div>`).join(''); $$('#l .ch').forEach(b => b.onclick = () => run(async () => { await pick(b.dataset.id); closeModal(); })); }), 250); };
}
async function fillHelp(o, wagonId) {
  let wag = null; const last = sessionStorage.getItem('fh_wagon');
  const id = wagonId || (last ? +last : null);
  if (id) wag = await api('/wagons/' + id).catch(() => null);
  const Z = { K: 104, M: 105, R1: 106, U: 107 };
  const first = (o.m.match(/\b(R1|M|K|U)\b/) || [])[1] || 'K';
  modal(`<div class="row"><b>Ausfüllhilfe – nur zur Ansicht, nicht druckbar</b><span style="flex:1"></span><button class="sec sm" id="cl">Schließen</button></div>
  <div class="two"><div><div class="card"><div class="muted">Wagen</div><div class="big" id="wn">${wag ? fmtN(wag.nummer) : '–'}</div><input id="q" placeholder="anderen Wagen suchen" style="margin-top:6px"><div id="l"></div></div>
  <div class="card"><div class="muted">Schadgruppe (erste Ziffer des Codes)</div><div class="big">${esc(o.c.split('.')[0])}</div><div class="muted" style="margin-top:6px">Schadcode</div><div class="big">${esc(o.c)}</div><div class="muted" style="margin-top:6px">Fehlerklasse</div><div class="big">${o.k ?? ''}</div><div class="muted" style="margin-top:6px">Schaden</div><div>${esc(o.de)}</div>${o.m ? `<div class="muted" style="margin-top:6px">Maßnahme laut Katalog</div><div>${zettelChips(o.m)}</div>` : ''}</div></div>
  <div><div class="row" id="tabs">${Object.keys(Z).map(k => `<button class="sm ${k === first ? '' : 'sec'}" data-k="${k}">Muster ${k}</button>`).join('')}</div><div class="view" style="margin-top:8px"><img id="im" src="/catalog/pages/${Z[first]}.jpg"></div></div></div>`, true);
  $('#cl').onclick = closeModal; $('#im').onclick = e => e.target.classList.toggle('z');
  $$('#tabs button').forEach(b => b.onclick = () => { $$('#tabs button').forEach(x => x.classList.add('sec')); b.classList.remove('sec'); $('#im').src = `/catalog/pages/${Z[b.dataset.k]}.jpg`; });
  let t; $('#q').oninput = () => { clearTimeout(t); t = setTimeout(() => run(async () => { const ws = await api('/wagons?search=' + encodeURIComponent($('#q').value)); $('#l').innerHTML = ws.slice(0, 8).map(w => `<div><button class="sm sec ch" data-n="${w.nummer}" data-id="${w.id}">${fmtN(w.nummer)}</button></div>`).join(''); $$('#l .ch').forEach(b => b.onclick = () => { $('#wn').textContent = fmtN(b.dataset.n); sessionStorage.setItem('fh_wagon', b.dataset.id); $('#l').innerHTML = ''; $('#q').value = ''; }); }), 250); };
}

// ================= Züge =================
const TF = { zug: '', wagen: '', von: '', bis: '', ersteller: '', status: '' }; // Filter bleibt beim Zurückgehen erhalten
const stBadge = s => s === 'abgeschlossen' ? '<span class="badge ok">🔒 abgeschlossen</span>' : '<span class="badge">offen</span>';
async function trainsView(app) {
  app.innerHTML = layout('zuege', `<h1>${siehtAlle() ? 'Alle Züge' : 'Meine Züge'}</h1>${darfSchreiben() ? '<p><button id="new">+ Neuer Zug</button></p>' : ''}
  <div class="card"><div class="grid"><div><label>Zugnummer</label><input data-f="zug"></div><div><label>Wagennummer (auch Teil)</label><input data-f="wagen" inputmode="numeric"></div><div><label>Datum von</label><input type="date" data-f="von"></div><div><label>Datum bis</label><input type="date" data-f="bis"></div>
   ${siehtAlle() ? '<div><label>Ersteller</label><select data-f="ersteller"><option value="">alle</option></select></div>' : ''}<div><label>Status</label><select data-f="status"><option value="">alle</option><option value="offen">offen</option><option value="abgeschlossen">abgeschlossen</option></select></div>
   <div><label>&nbsp;</label><button class="sec" id="fx">Filter zurücksetzen</button></div></div></div><div class="card tablew" id="lst"></div>`);
  let seq = 0;
  const load = () => run(async () => {
    const my = ++seq, r = await api('/trains?' + new URLSearchParams(Object.entries(TF).filter(([, v]) => v)));
    if (my !== seq || !$('#fx')) return;
    const es = $('[data-f=ersteller]'); if (es) { es.innerHTML = '<option value="">alle</option>' + r.ersteller.map(e => `<option value="${e.id}">${esc(e.name)}${e.id === ME.id ? ' (ich)' : ''}</option>`).join(''); es.value = TF.ersteller; }
    $('#lst').innerHTML = (r.total > r.rows.length ? `<div class="warn">${r.rows.length} von ${r.total} Zügen angezeigt, bitte Filter benutzen.</div>` : '') + (r.rows.length ? `<table><tr><th>Zug</th><th>Datum</th><th>Status</th><th>Ersteller</th><th class="num">Wagen</th><th>Zuletzt geändert</th><th></th></tr>${r.rows.map(t => `<tr data-id="${t.id}"><td><a href="#/zug/${t.id}">${esc(t.titel)}</a></td><td>${esc(deTag(t.datum))}</td><td>${stBadge(t.status)}</td><td>${esc(t.ersteller || 'unbekannt')}</td><td class="num">${t.n}</td><td>${esc(t.updated_by)} · ${new Date(t.updated_at).toLocaleString('de-DE')}</td><td>${darfSchreiben() ? '<button class="sm sec cp">Als Vorlage kopieren</button> ' : ''}${t.darf_bearbeiten && t.status === 'offen' ? '<button class="sm red dl">Löschen</button>' : ''}</td></tr>`).join('')}</table>` : `<p class="muted">${Object.values(TF).some(Boolean) ? 'Keine Züge zu diesem Filter gefunden.' : 'Noch kein Zug angelegt.'}</p>`);
    $$('.cp').forEach(b => b.onclick = () => run(async () => { const x = await api(`/trains/${b.closest('tr').dataset.id}/copy`, { method: 'POST' }); location.hash = '#/zug/' + x.id; }));
    $$('.dl').forEach(b => b.onclick = () => { if (confirm('Zug wirklich löschen?')) run(async () => { await api('/trains/' + b.closest('tr').dataset.id, { method: 'DELETE' }); load(); }); });
  });
  let ft; $$('[data-f]').forEach(i => { i.value = TF[i.dataset.f]; i.oninput = () => { TF[i.dataset.f] = i.value; clearTimeout(ft); ft = setTimeout(load, 250); }; });
  $('#fx').onclick = () => { Object.keys(TF).forEach(k => TF[k] = ''); $$('[data-f]').forEach(i => i.value = ''); load(); };
  if ($('#new')) $('#new').onclick = neuerZug;
  load();
}
const neuerZug = () => run(async () => { const r = await api('/trains', { method: 'POST', body: { titel: 'Neuer Zug', data: { zug: '', datum: isoTag(), name: ME.name, von: '', nach: '', minbrh: null, vmax: null, bremsstellung: 'P', gefahrgut: false, wagons: [], loks: [], abst: { sich: 'druck' }, vorb: {} } } }); location.hash = '#/zug/' + r.id; });

// ================= Start (Dashboard) =================
const isoTag = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; // Ortszeit, nicht UTC
const deTag = s => String(s || '').split('-').reverse().join('.');
const strecke = t => [t.von, t.nach].filter(Boolean).map(esc).join(' → ');
async function startView(app) {
  app.innerHTML = layout('start', '<h1>Start</h1><p class="muted" id="ld">lädt …</p>');
  const r = await run(() => api('/dashboard?heute=' + isoTag())); if (!$('#ld')) return;
  if (!r) { $('#ld').textContent = 'Übersicht konnte nicht geladen werden. Schadcodes sind auch offline verfügbar.'; return; }
  const nurLes = ME.role === 'dispo', offenT = nurLes ? 'Offene Züge' : 'Meine offenen Züge';
  const liste = (ts, leer, mitErst) => ts.length ? `<div class="tablew"><table><tr><th>Zug</th><th>Datum</th><th>Strecke</th><th class="num">Wagen</th><th>Status</th>${mitErst ? '<th>Ersteller</th>' : ''}</tr>${ts.map(t => `<tr><td><a href="#/zug/${t.id}">${esc(t.zug ? 'Zug ' + t.zug : t.titel)}</a>${t.status === 'offen' && t.warn.length ? ` <span class="badge red" title="${esc(t.warn.join('\n'))}">⚠ ${t.warn.length}</span>` : ''}</td><td>${esc(deTag(t.datum))}</td><td>${strecke(t)}</td><td class="num">${t.n}</td><td>${stBadge(t.status)}</td>${mitErst ? `<td>${esc(t.ersteller || 'unbekannt')}</td>` : ''}</tr>`).join('')}</table></div>` : `<p class="muted">${leer}</p>`;
  const mehr = (n, k, ziel) => n > k ? `<p class="muted">${k} von ${n} angezeigt.${ziel ? ` <a href="#/${ziel}">Alle anzeigen</a>` : ''}</p>` : '';
  app.innerHTML = layout('start', `<div class="row" style="margin-bottom:12px"><h1 style="margin:0">Start</h1><span class="sp" style="flex:1"></span>${darfSchreiben() ? '<button id="new">+ Neuer Zug</button>' : ''}</div>
  <div class="sum kach" style="margin-bottom:12px"><div>${offenT}<b>${r.offen_n}</b></div><div>Züge heute<b>${r.heute.length}</b></div><div>Offene Züge mit Hinweisen<b class="${r.warn_n ? 'err' : ''}">${r.warn_n}</b></div><div>Wagen mit offenen Schäden<b class="${r.schaeden_n ? 'err' : ''}">${r.schaeden_n}</b></div></div>
  <div class="card"><h2>Züge heute</h2>${liste(r.heute, 'Heute keine Züge.', siehtAlle())}</div>
  <div class="card"><h2>${offenT}</h2>${liste(r.offen, 'Keine offenen Züge.', nurLes)}${mehr(r.offen_n, r.offen.length, 'zuege')}</div>
  <div class="card"><h2>Offene Züge mit Hinweisen</h2>${r.warn.length ? r.warn.map(t => `<div class="warn"><a href="#/zug/${t.id}"><b>${esc(t.titel)}</b></a>${siehtAlle() ? ` <span class="muted">${esc(t.ersteller || 'unbekannt')}</span>` : ''}<br>${t.warn.map(esc).join('<br>')}</div>`).join('') : '<p class="muted">Keine Hinweise.</p>'}${mehr(r.warn_n, r.warn.length)}${r.geprueft ? `<p class="muted">Geprüft wurden die ${r.geprueft} zuletzt geänderten offenen Züge.</p>` : ''}</div>
  <div class="card"><h2>Wagen mit offenen Schäden</h2>${r.schaeden.length ? `<div class="tablew"><table><tr><th>Wagen</th><th>Gattung</th><th class="num">Offen</th><th>Letzte Meldung</th></tr>${r.schaeden.map(w => `<tr><td><a href="#" class="wo" data-id="${w.id}">${fmtN(w.nummer)}</a></td><td>${esc(w.gattung)}</td><td class="num">${w.n}</td><td style="white-space:normal;min-width:200px">${esc(w.text)} <span class="muted">${new Date(w.zuletzt).toLocaleDateString('de-DE')}</span></td></tr>`).join('')}</table></div>` : '<p class="muted">Keine offenen Schäden.</p>'}${mehr(r.schaeden_n, r.schaeden.length, istWM() ? 'schaeden' : '')}</div>`);
  if ($('#new')) $('#new').onclick = neuerZug;
  $$('.wo').forEach(a => a.onclick = ev => { ev.preventDefault(); wagonDialog(+a.dataset.id, () => { if (route()[0] === 'start' || !route().length) startView(app); }); });
}

// ================= Dispo-Ansicht (Dispo, Admin) =================
let DTAG = null;
async function dispoView(app) {
  if (!istDispo()) { location.hash = '#/start'; return; }
  DTAG ||= isoTag();
  app.innerHTML = layout('dispo', `<h1>Dispo</h1><div class="card"><div class="row" style="margin-bottom:8px"><h2 style="margin:0">Züge am</h2><button class="sm sec" id="dv" title="Vorheriger Tag">◀</button><input type="date" id="dd" style="width:auto"><button class="sm sec" id="dn" title="Nächster Tag">▶</button><button class="sm sec" id="dh">Heute</button></div><div id="dz"></div></div>
  <div class="card"><h2>Wagenstandorte</h2><p class="muted">Letzte Abstellung laut Meldezettel Abstellung (Betriebsstelle im Zug eingetragen). „Danach auch in“ zeigt Züge vom selben oder einem späteren Tag – dann steht der Wagen evtl. nicht mehr dort.</p><div class="row" style="margin-bottom:8px"><input id="sw" placeholder="Wagennummer (auch Teil)" inputmode="numeric" style="max-width:240px"><input id="so" placeholder="Betriebsstelle" style="max-width:240px"></div><div class="tablew" id="sl"></div></div>`);
  let s1 = 0, s2 = 0;
  const zl = t => `<a href="#/zug/${t.id}">${esc(t.titel)}</a>`;
  const tag = () => run(async () => {
    const my = ++s1; $('#dd').value = DTAG;
    const r = await api('/dispo?datum=' + DTAG); if (my !== s1 || !$('#dz')) return;
    $('#dz').innerHTML = r.doppelt.map(w => `<div class="warn">⚠ ${w.lok ? 'Lok im Schlepp' : 'Wagen'} ${fmtN(w.nummer)} steht an diesem Tag in mehreren Zügen: ${w.zuege.map(zl).join(', ')}</div>`).join('') + (r.zuege.length ? `<div class="tablew"><table><tr><th>Zug</th><th>Von</th><th>Nach</th><th class="num">Wagen</th><th class="num">Länge m</th><th class="num">Gewicht t</th><th class="num">Brh. vorh./erf.</th><th>Status</th><th>Ersteller</th><th>Hinweise</th></tr>${r.zuege.map(t => `<tr><td><a href="#/zug/${t.id}">${esc(t.zug || t.titel)}</a></td><td>${esc(t.von)}</td><td>${esc(t.nach)}</td><td class="num">${t.n}</td><td class="num">${fmtDe(t.laenge)}</td><td class="num">${t.gewicht ?? ''}</td><td class="num ${t.minbrh && t.vorh < t.minbrh ? 'err' : ''}">${t.vorh ?? ''} / ${t.minbrh ?? '–'}</td><td>${stBadge(t.status)}</td><td>${esc(t.ersteller || 'unbekannt')}</td><td style="white-space:normal;min-width:180px">${t.warn.map(esc).join('<br>')}</td></tr>`).join('')}</table></div><p class="muted">Länge und Gewicht: Gesamtzug mit Triebfahrzeugen.</p>` : '<p class="muted">Keine Züge an diesem Tag.</p>');
  });
  const orte = () => run(async () => {
    const my = ++s2, r = await api(`/dispo/standorte?wagen=${encodeURIComponent($('#sw').value)}&ort=${encodeURIComponent($('#so').value)}`); if (my !== s2 || !$('#sl')) return;
    $('#sl').innerHTML = (r.total > r.rows.length ? `<div class="warn">${r.rows.length} von ${r.total} Wagen angezeigt, bitte Suche benutzen.</div>` : '') + (r.rows.length ? `<table><tr><th>Wagen</th><th>Gattung</th><th>Betriebsstelle</th><th>Gleis</th><th>Abgestellt am</th><th>Aus Zug</th><th>Danach auch in</th></tr>${r.rows.map(w => `<tr><td>${fmtN(w.nummer)}</td><td>${esc(w.gattung)}</td><td>${esc(w.bst)}</td><td>${esc(w.gleis)}</td><td>${esc(deTag(w.datum))} ${esc(w.uhrzeit)}</td><td>${zl({ id: w.zug_id, titel: w.titel })}</td><td style="white-space:normal">${(w.danach || []).map(zl).join(', ')}</td></tr>`).join('')}</table>` : '<p class="muted">Keine Abstellungen gefunden.</p>');
  });
  const um = n => { const [y, m, d] = DTAG.split('-').map(Number); DTAG = isoTag(new Date(y, m - 1, d + n)); tag(); };
  $('#dv').onclick = () => um(-1); $('#dn').onclick = () => um(1); $('#dh').onclick = () => { DTAG = isoTag(); tag(); };
  $('#dd').onchange = e => { if (e.target.value) { DTAG = e.target.value; tag(); } else e.target.value = DTAG; };
  let t; $('#sw').oninput = $('#so').oninput = () => { clearTimeout(t); t = setTimeout(orte, 250); };
  tag(); orte();
}

// ================= Schadmeldungen (Wagenmeister, Admin) =================
async function damagesView(app) {
  if (!istWM()) { location.hash = '#/zuege'; return; }
  app.innerHTML = layout('schaeden', `<h1>Schadmeldungen</h1><div class="sum" id="ds" style="margin-bottom:12px"></div>
  <div class="row" style="margin-bottom:10px"><select id="df" style="max-width:180px"><option value="offen">offen</option><option value="behoben">behoben</option><option value="alle">alle</option></select><input id="dq" placeholder="Wagennummer, Schadcode, Text oder Melder" style="max-width:360px"></div><div class="card tablew" id="lst"></div>`);
  const dt = x => new Date(x).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' });
  let seq = 0;
  const load = () => run(async () => {
    const my = ++seq, r = await api(`/damages?status=${$('#df').value}&search=${encodeURIComponent($('#dq').value)}`);
    if (my !== seq || !$('#dq')) return;
    $('#ds').innerHTML = `<div>Offene Schäden<b>${r.offen.n}</b></div><div>Betroffene Wagen<b>${r.offen.wagen}</b></div>`;
    $('#lst').innerHTML = (r.total > r.rows.length ? `<div class="warn">${r.rows.length} von ${r.total} Meldungen angezeigt, bitte Suche benutzen.</div>` : '') + (r.rows.length ? `<table><tr><th>Status</th><th>Wagen</th><th>Gattung</th><th>Code</th><th>Schaden</th><th>Gemeldet</th><th>Behoben</th><th></th></tr>${r.rows.map(d => `<tr data-id="${d.id}"><td><span class="badge ${d.status === 'offen' ? 'red' : 'ok'}">${d.status}</span></td><td><a href="#" class="wo" data-id="${d.wagon_id}">${fmtN(d.nummer)}</a></td><td>${esc(d.gattung)}</td><td>${esc(d.code || '')}</td><td style="white-space:normal;min-width:240px">${esc(d.text)}</td><td>${esc(d.created_by)}<br><span class="muted">${dt(d.created_at)}</span></td><td>${d.fixed_at ? `${esc(d.fixed_by)}<br><span class="muted">${dt(d.fixed_at)}</span>` : ''}</td><td><button class="sm sec tg">${d.status === 'offen' ? 'Als behoben markieren' : 'Wieder öffnen'}</button></td></tr>`).join('')}</table>` : '<p class="muted">Keine Schadmeldungen gefunden.</p>');
    $$('#lst .wo').forEach(a => a.onclick = ev => { ev.preventDefault(); wagonDialog(+a.dataset.id, load); });
    $$('#lst .tg').forEach(b => b.onclick = () => run(async () => { const d = r.rows.find(x => x.id === +b.closest('tr').dataset.id); await api('/damages/' + d.id, { method: 'PUT', body: { status: d.status === 'offen' ? 'behoben' : 'offen' } }); toast(d.status === 'offen' ? 'Als behoben markiert' : 'Wieder geöffnet'); load(); }));
  });
  let t; $('#dq').oninput = () => { clearTimeout(t); t = setTimeout(load, 250); }; $('#df').onchange = load;
  load();
}

const ACTS = ['1. ordnungsgemäßer Kuppelzustand geprüft', '2. wagentechnische Behandlung Stufe __ durchgeführt', '3. volle Bremsprobe durchgeführt', '4. Schlusssignal angebracht', '5. Nummer der Beförderungsanordnung(en) dem Fahrdienstleiter mitgeteilt', '6. Triebfahrzeug(e) gekuppelt', '7. Sicherung gegen unbeabsichtigtes Bewegen aufgehoben', '8. vereinfachte Bremsprobe durchgeführt'];
let TR = null, saveT = null, WAG = {}; // WAG: id -> Wagenzeile (für Anzeige)

async function trainView(app, id) {
  const t = await run(() => api('/trains/' + id)); if (!t) return;
  TR = t; const d = TR.data; d.wagons ||= []; d.loks ||= []; d.abst ||= {}; d.vorb ||= {}; d.vorb.acts ||= ACTS.map(() => ({ s: '', t: '', name: '' })); d.vorb.zusatz ||= ['', '', '', '', ''];
  const reloadWagons = async () => { const ids = d.wagons.filter(e => !e.lok).map(e => e.id); const ws = t.stamm ? t.stamm.wagons : ids.length ? await api('/wagons?ids=' + ids.join(',')) : []; WAG = Object.fromEntries(ws.map(w => [w.id, w])); };
  await reloadWagons();
  const zu = t.status === 'abgeschlossen', RO = zu || !t.darf_bearbeiten; // RO: nur Ansicht
  const locos = t.stamm ? t.stamm.locos : await api('/locos'); const LOC = Object.fromEntries(locos.map(l => [l.id, l]));
  const f = (k, l, extra = '') => `<div><label>${l}</label><input data-k="${k}" value="${esc(d[k])}" ${extra}></div>`;
  app.innerHTML = layout('zuege', `<div class="row"><a href="#/zuege">← Alle Züge</a><span class="muted" id="st"></span></div>
  <h1><span id="ttl">${esc(TR.titel)}</span> ${stBadge(t.status)}</h1>
  <div class="card"><div class="row"><span>Erstellt von <b>${esc(t.ersteller || 'unbekannt')}</b></span><span class="sp" style="flex:1"></span>${t.darf_bearbeiten ? (zu ? '<button class="sec" id="auf">Wieder öffnen</button>' : '<button id="zu">🔒 Abschließen</button>') : ''}${RO && darfSchreiben() ? '<button class="sec" id="kop">Als Vorlage kopieren</button>' : ''}</div>
   ${zu ? '<p class="muted">Abgeschlossen: Stammdaten und Berechnung sind eingefroren, spätere Änderungen an Wagen oder Loks wirken sich nicht aus.</p>' : (RO ? '<p class="muted">Nur Ansicht – bearbeiten darf nur der Ersteller oder ein Admin.</p>' : '')}
   ${t.log.length ? `<div class="muted">${t.log.map(l => `${esc(l.aktion)}: ${esc(l.wer)} · ${new Date(l.am).toLocaleString('de-DE')}`).join('<br>')}</div>` : ''}</div>
  <div class="card"><h2>PDF-Vordrucke</h2><div class="row">${[['wagenliste', 'Wagenliste'], ['bremszettel', 'Bremszettel'], ['abstellung', 'Meldezettel Abstellung'], ['zugvorbereitung', 'Meldezettel Zugvorbereitung'], ['alle', 'Alle vier']].map(([k, l]) => `<button class="pdf ${k === 'alle' ? '' : 'sec'}" data-k="${k}">${l}</button>`).join('')}</div><div id="warn"></div></div>
  <div class="card"><h2>Kopf</h2><div class="grid">${f('zug', 'Zugnummer')}${f('datum', 'Datum', 'type="date"')}${f('name', 'Name (Zugführer / Druckschrift)')}${f('von', 'Ab Betriebsstelle')}${f('nach', 'Bestimmungsbahnhof (Standard)')}
   <div><label>Mindestbremshundertstel</label><input data-k="minbrh" data-n="1" inputmode="numeric" value="${esc(d.minbrh)}"></div><div><label>Zuggeschwindigkeit lt. Fahrplan (km/h)</label><input data-k="vmax" data-n="1" inputmode="numeric" value="${esc(d.vmax)}"></div>
   <div><label>Bremsstellung</label><select data-k="bremsstellung"><option ${d.bremsstellung === 'G' ? 'selected' : ''}>G</option><option ${d.bremsstellung !== 'G' ? 'selected' : ''}>P</option></select></div><div><label><input type="checkbox" data-k="gefahrgut" ${d.gefahrgut ? 'checked' : ''}> Fahrzeuge mit gefährlichen Gütern</label></div></div></div>
  <div class="card"><h2>Triebfahrzeuge</h2><div class="row" id="loks"></div><div class="row ro-weg" style="margin-top:8px"><select id="lsel"><option value="">Lok hinzufügen …</option>${locos.map(l => `<option value="${l.id}">${l.name ? esc(l.name) + ' · ' : ''}${fmtN(l.nummer)}</option>`).join('')}</select></div></div>
  <div class="card"><h2>Wagen</h2><div class="row ro-weg" style="margin-bottom:8px"><input id="wq" placeholder="Wagen suchen (Nummer oder Gattung) und hinzufügen" style="max-width:380px"><button class="sec" id="wnew">+ Neuer Wagen</button><button class="sec" id="wrev" title="Erster Wagen wird letzter und umgekehrt">⇅ Reihung umkehren</button></div><div id="wres"></div><div class="tablew" id="wt"></div></div>
  <div class="card"><h2>Zusammenfassung</h2><div id="sum" class="sum"></div></div>
  <div class="card"><h2>Meldezettel Abstellung</h2><div class="grid"><div><label>Betriebsstelle</label><input data-a="bst" value="${esc(d.abst.bst)}"></div><div><label>Gleis</label><input data-a="gleis" value="${esc(d.abst.gleis)}"></div><div><label>Uhrzeit</label><input data-a="uhrzeit" type="time" value="${esc(d.abst.uhrzeit)}"></div><div><label>Sicherung</label><select data-a="sich"><option value="druck" ${d.abst.sich !== 'tfz' ? 'selected' : ''}>nur mit Druckluftbremse</option><option value="tfz" ${d.abst.sich === 'tfz' ? 'selected' : ''}>nur mit Triebfahrzeug</option></select></div></div><p class="muted">Gewicht und Achsen: nur Wagenzug (ohne Lok). Hemmschuhe / Feststellbremsen / Lastwechsel pro Wagen in der Wagentabelle ankreuzen – mehr als 10 Wagen ergeben weitere Blätter.</p></div>
  <div class="card"><h2>Meldezettel Zugvorbereitung</h2><div class="grid"><div><label>Betriebsstelle</label><input data-v="bst" value="${esc(d.vorb.bst)}" placeholder="${esc(d.von)}"></div><div><label>Gleis</label><input data-v="gleis" value="${esc(d.vorb.gleis)}"></div>
   <div><label>Beförderungs-/Begleitpapiere</label><select data-v="pap" data-n="1"><option value="">–</option><option value="1" ${d.vorb.pap == 1 ? 'selected' : ''}>vollzählig</option><option value="2" ${d.vorb.pap == 2 ? 'selected' : ''}>Zug verkehrt ohne</option></select></div>
   <div><label>Beförderungsanordnung(en)</label><select data-v="ba" data-n="1"><option value="">–</option><option value="1" ${d.vorb.ba == 1 ? 'selected' : ''}>vollzählig</option><option value="2" ${d.vorb.ba == 2 ? 'selected' : ''}>Dauer-BA / ohne BA</option></select></div>
   <div><label>Stufe der wagentechn. Behandlung</label><input data-v="stufe" value="${esc(d.vorb.stufe)}"></div></div>
   <div class="tablew" style="margin-top:8px"><table><tr><th>Tätigkeit</th><th>Status</th><th>Uhrzeit</th><th>Name (leer = oben)</th></tr>${ACTS.map((a, i) => `<tr data-i="${i}"><td>${esc(a)}</td><td><select class="as"><option value="">–</option><option value="ok" ${d.vorb.acts[i].s === 'ok' ? 'selected' : ''}>durchgeführt</option><option value="offen" ${d.vorb.acts[i].s === 'offen' ? 'selected' : ''}>noch offen (Auftrag)</option></select></td><td><input class="at" type="time" value="${esc(d.vorb.acts[i].t)}"></td><td><input class="an" value="${esc(d.vorb.acts[i].name)}"></td></tr>`).join('')}</table></div>
   <h2 style="margin-top:10px">Noch auszuführende Zusatzarbeiten</h2>${d.vorb.zusatz.map((z, i) => `<input class="zs" data-i="${i}" value="${esc(z)}" style="margin-bottom:4px" placeholder="Zeile ${i + 1}">`).join('')}</div>`);

  const sched = () => { if (RO) return; $('#st').textContent = ' · speichert …'; clearTimeout(saveT); saveT = setTimeout(saveNow, 600); };
  const saveNow = async () => { if (RO) return true; clearTimeout(saveT); try { const titel = (d.zug ? 'Zug ' + d.zug : 'Neuer Zug') + (d.datum ? ' · ' + d.datum.split('-').reverse().join('.') : ''); TR.titel = titel; await api('/trains/' + id, { method: 'PUT', body: { titel, data: d } }); $('#st') && ($('#st').textContent = ' · gespeichert'); $('#ttl') && ($('#ttl').textContent = titel); refresh(); return true; } catch (e) { toast(e.message, true); return false; } };
  $$('[data-k]').forEach(i => { const h = () => { const k = i.dataset.k; d[k] = i.type === 'checkbox' ? i.checked : i.dataset.n ? (i.value === '' ? null : parseInt(i.value)) : i.value; sched(); }; i.oninput = h; i.onchange = h; });
  $$('[data-a]').forEach(i => { const h = () => { d.abst[i.dataset.a] = i.value; sched(); }; i.oninput = h; i.onchange = h; });
  $$('[data-v]').forEach(i => { const h = () => { d.vorb[i.dataset.v] = i.dataset.n ? (i.value ? parseInt(i.value) : null) : i.value; sched(); }; i.oninput = h; i.onchange = h; });
  $$('tr[data-i]').forEach(tr => { const i = +tr.dataset.i; const a = d.vorb.acts[i]; $('.as', tr).onchange = e => { a.s = e.target.value; if (a.s === 'ok' && !a.t) { a.t = new Date().toTimeString().slice(0, 5); $('.at', tr).value = a.t; } sched(); }; $('.at', tr).oninput = e => { a.t = e.target.value; sched(); }; $('.an', tr).oninput = e => { a.name = e.target.value; sched(); }; });
  $$('.zs').forEach(i => i.oninput = () => { d.vorb.zusatz[+i.dataset.i] = i.value; sched(); });
  $$('.pdf').forEach(b => b.onclick = async () => { await saveNow(); window.open(`/api/trains/${id}/pdf/${b.dataset.k}`, '_blank'); });

  const drawLoks = () => { $('#loks').innerHTML = d.loks.length ? d.loks.map((e, i) => `<span class="chip">${LOC[e.id]?.name ? esc(LOC[e.id].name) + ' · ' : ''}${fmtN(LOC[e.id]?.nummer || '?')} <a href="#" data-i="${i}" class="rl">✕</a></span>`).join('') : '<span class="muted">Keine Lok (Spalte „arbeitende Triebfahrzeuge“ bleibt leer)</span>'; $$('.rl').forEach(a => a.onclick = ev => { ev.preventDefault(); d.loks.splice(+a.dataset.i, 1); drawLoks(); sched(); }); };
  $('#lsel').onchange = e => { if (e.target.value) { d.loks.push({ id: +e.target.value }); e.target.value = ''; drawLoks(); sched(); } };
  drawLoks();

  if ($('#zu')) $('#zu').onclick = () => run(async () => {
    if (!await saveNow()) return;
    const c = await api(`/trains/${id}/calc`), w = [...c.warn, ...c.damage_warn.map(x => '⚠ ' + x)];
    if (!confirm(`Zug abschließen? Er lässt sich danach nur nach „Wieder öffnen“ ändern.${w.length ? '\n\nHinweise:\n' + w.map(x => '• ' + x).join('\n') : ''}`)) return;
    await api(`/trains/${id}/close`, { method: 'POST' }); toast('Abgeschlossen'); render();
  });
  if ($('#auf')) $('#auf').onclick = () => { if (confirm('Zug wieder öffnen? Danach gelten wieder die aktuellen Stammdaten.')) run(async () => { await api(`/trains/${id}/reopen`, { method: 'POST' }); render(); }); };
  if ($('#kop')) $('#kop').onclick = () => run(async () => { const x = await api(`/trains/${id}/copy`, { method: 'POST' }); location.hash = '#/zug/' + x.id; });
  const sperren = () => { if (!RO) return; $$('main input, main select').forEach(i => i.disabled = true); $$('.ro-weg, #wt .up, #wt .dn, #wt .rm, .rl').forEach(x => x.remove()); $$('#wt a.wo').forEach(a => a.replaceWith(a.textContent)); };

  let calcRes = null;
  // Feste Gruppe (gr/grn am Eintrag) bleibt im Zug ein Block; spätere Änderungen an der Gruppe wirken nicht auf den Zug
  const bloecke = () => { const b = []; d.wagons.forEach((e, i) => { const v = b[b.length - 1]; if (e.gr && v && d.wagons[v.i].gr === e.gr) v.n++; else b.push({ i, n: 1 }); }); return b; };
  const drawTable = () => {
    const kopf = new Map(bloecke().filter(b => d.wagons[b.i].gr).map(b => [b.i, b.n]));
    const pfeile = i => `<button class="sm sec up" data-i="${i}">↑</button><button class="sm sec dn" data-i="${i}">↓</button><button class="sm sec rm" data-i="${i}">✕</button>`;
    const grz = (e, i) => kopf.has(i) ? `<tr class="grz"><td colspan="13"><span class="badge">Gruppe</span> <b>${esc(e.grn)}</b> · ${kopf.get(i)} Fahrzeuge &nbsp; ${kopf.get(i) > 1 ? `<button class="sm sec dreh ro-weg" data-i="${i}" title="Gruppe drehen">⇄</button>` : ''}${pfeile(i)}</td></tr>` : '';
    $('#wt').innerHTML = d.wagons.length ? `<table><tr><th>#</th><th>Wagennummer</th><th>Gatt.</th><th class="num">Achs.</th><th class="num">Eigen t</th><th>Ladung t</th><th class="num">Gesamt t</th><th class="num">Brems-gew.</th><th>Von</th><th>Nach</th><th>Bemerkung</th><th>Abstellsicherung</th><th></th></tr>${d.wagons.map((e, i) => { const w = e.lok ? lokAsWagon(LOC[e.id]) : WAG[e.id]; if (!w) return `${grz(e, i)}<tr><td>${i + 1}</td><td colspan="10" class="err">Wagen nicht mehr in DB</td><td><button class="sm sec rm" data-i="${i}">✕</button></td></tr>`; const r = calcRes && calcRes.wagons.find(x => x.id === e.id && !!x.lok === !!e.lok); e.abst ||= {};
      return `${grz(e, i)}<tr data-i="${i}"${e.gr ? ' class="ing"' : ''}><td>${i + 1}</td><td><a href="#" class="wo" data-id="${w.id}">${fmtN(w.nummer)}</a>${e.lok ? ' <span class="badge">Lok</span>' : ''} ${w.offene_schaeden ? `<span class="badge red" title="offene Schäden">⚠ ${w.offene_schaeden}</span>` : ''}</td><td>${esc(w.gattung)}</td><td class="num">${w.achsen}</td><td class="num">${fmtDe(w.eigengewicht)}</td><td><input class="ld" inputmode="decimal" value="${esc(e.lad || '')}" style="width:70px"></td><td class="num gt">${r ? r.tot : ''}</td><td><input class="bwo${e.bwo != null && e.bwo !== '' ? ' ov' : ''}" inputmode="decimal" value="${esc(e.bwo != null && e.bwo !== '' ? e.bwo : (r ? r.bw : ''))}" style="width:70px" title="Zum Überschreiben (z. B. 0 bei abgesperrter Bremse) eingeben, leeren = Stammdaten"></td><td><input class="vn" value="${esc(e.von || '')}" placeholder="${esc(d.von)}" style="width:120px"></td><td><input class="nc" value="${esc(e.nach || '')}" placeholder="${esc(d.nach)}" style="width:120px"></td><td><input class="bm" value="${esc(e.bem || '')}" placeholder="Bemerkung" style="width:150px"></td><td><label><input type="checkbox" class="ab" data-k="hemm" ${e.abst.hemm ? 'checked' : ''}>Hemmschuh</label> ${hbArt(w) ? `<label><input type="checkbox" class="ab" data-k="fest" ${e.abst.fest ? 'checked' : ''}>Feststellbr.</label> ` : ''}${w.bremsart === 'lastwechsel' ? `<label><input type="checkbox" class="ab" data-k="lw" ${e.abst.lw ? 'checked' : ''}>Lastwechsel</label>` : ''}</td><td>${e.gr ? '' : pfeile(i)}</td></tr>`; }).join('')}</table>` : '<p class="muted">Noch keine Wagen im Zug.</p>';
    $$('#wt tr[data-i]').forEach(tr => { const e = d.wagons[+tr.dataset.i]; const g = s => $(s, tr); if (g('.ld')) { g('.ld').oninput = ev => { e.lad = num(ev.target.value) || 0; sched(); }; g('.bwo').oninput = ev => { const v = num(ev.target.value); if (v == null) delete e.bwo; else e.bwo = v; ev.target.classList.toggle('ov', v != null); sched(); }; g('.bm').oninput = ev => { e.bem = ev.target.value; sched(); }; g('.vn').oninput = ev => { e.von = ev.target.value; sched(); }; g('.nc').oninput = ev => { e.nach = ev.target.value; sched(); }; $$('.ab', tr).forEach(c => c.onchange = () => { e.abst[c.dataset.k] = c.checked; sched(); }); const wo = g('.wo'); wo.onclick = ev => { ev.preventDefault(); if (e.lok) { locoDialog(LOC[e.id]); return; } wagonDialog(+wo.dataset.id, async () => { await reloadWagons(); drawTable(); sched(); }); }; } });
    const block = i => bloecke().find(b => b.i <= i && i < b.i + b.n);
    const mv = (i, um) => { const b = bloecke(), k = b.findIndex(x => x.i <= i && i < x.i + x.n), j = k + um; if (j < 0 || j >= b.length) return; const t = b.map(x => d.wagons.slice(x.i, x.i + x.n)); [t[k], t[j]] = [t[j], t[k]]; d.wagons.splice(0, d.wagons.length, ...t.flat()); drawTable(); sched(); };
    $$('#wt .dreh').forEach(b => b.onclick = () => { const x = block(+b.dataset.i); d.wagons.splice(x.i, x.n, ...d.wagons.slice(x.i, x.i + x.n).reverse()); drawTable(); sched(); });
    $$('#wt .up').forEach(b => b.onclick = () => mv(+b.dataset.i, -1)); $$('#wt .dn').forEach(b => b.onclick = () => mv(+b.dataset.i, 1));
    $$('#wt .rm').forEach(b => b.onclick = () => { const x = b.closest('.grz') ? block(+b.dataset.i) : { i: +b.dataset.i, n: 1 }; d.wagons.splice(x.i, x.n); drawTable(); sched(); });
  };
  const refresh = async () => {
    try { calcRes = await api(`/trains/${id}/calc`); } catch { return; }
    const c = calcRes.c;
    $('#sum').innerHTML = [['Wagen', calcRes.wagons.length], ['Gewicht Wagenzug', c.T + ' t'], ['Bremsgewicht Wagenzug', c.BW + ' t'], ['Achsen', c.AX], ['Länge Wagenzug', fmtDe(c.L) + ' m'], ['Gesamtzug Gewicht', c.GT + ' t'], ['Gesamtzug Bremsgewicht', c.GBW + ' t'], ['Bremshundertstel vorhanden', c.vorh], ['Bremshundertstel erforderlich', calcRes.minbrh ?? '–'], ['Fehlende Bremshundertstel', c.fehl ?? '–'], ['Erforderl. gebremste Achsen', c.erf_achsen], ['Festhaltekraft Summe Wagen', fmtDe(c.festhalt) + ' kN']].map(([l, v]) => `<div>${l}<b class="${l.startsWith('Fehlende') && v > 0 ? 'err' : ''}">${v}</b></div>`).join('');
    $('#warn').innerHTML = [...calcRes.warn, ...(calcRes.damage_warn || []).map(x => '⚠ ' + x)].map(w => `<div class="warn">${esc(w)}</div>`).join('');
    $$('#wt tr[data-i]').forEach(tr => { const e = d.wagons[+tr.dataset.i]; const r = calcRes.wagons.find(x => x.id === e.id && !!x.lok === !!e.lok); if (r && $('.gt', tr)) { $('.gt', tr).textContent = r.tot; const i = $('.bwo', tr); i.classList.toggle('ov', r.bwo); if (document.activeElement !== i) i.value = r.bw; i.title = r.bwo ? `überschrieben (Stammdaten: ${r.bw_std} t) – leeren = Stammdaten` : 'Zum Überschreiben (z. B. 0 bei abgesperrter Bremse) eingeben, leeren = Stammdaten'; } });
  };
  if (!RO) $('#wrev').onclick = () => { if (d.wagons.length < 2) return; d.wagons.reverse(); drawTable(); sched(); toast('Wagenreihung umgekehrt'); };
  drawTable(); sperren(); refresh();

  const addGruppe = async (g, gedreht) => {
    const dop = g.fz.find(f => d.wagons.some(e => e.id === f.id && !!e.lok === f.lok) || (f.lok && d.loks.some(e => e.id === f.id)));
    if (dop) { toast(`${fmtN(dop.nummer)} ist schon im Zug`, true); return; }
    const kaputt = g.fz.filter(f => f.schaeden);
    if (kaputt.length) {
      const l = await Promise.all(kaputt.map(async f => (await api(`/wagons/${f.id}/damages`)).filter(x => x.status === 'offen').map(x => `• ${fmtN(f.nummer)}: ${x.code ? x.code + ' ' : ''}${x.text} (${x.created_by})`)));
      if (!confirm(`⚠ Gruppe ${g.name} hat offene Schäden:\n\n${l.flat().join('\n')}\n\nTrotzdem in den Zug einstellen?`)) return;
    }
    const ids = g.fz.filter(f => !f.lok).map(f => f.id); if (ids.length) (await api('/wagons?ids=' + ids.join(','))).forEach(w => { WAG[w.id] = w; });
    if (g.fz.some(f => f.lok && !LOC[f.id])) (await api('/locos')).forEach(l => { LOC[l.id] ||= l; });
    d.wagons.push(...(gedreht ? [...g.fz].reverse() : g.fz).map(f => ({ id: f.id, ...(f.lok ? { lok: true } : {}), lad: 0, abst: {}, gr: g.id, grn: g.name })));
    drawTable(); sched(); $('#wres').innerHTML = ''; $('#wq').value = '';
  };
  const gruppeVon = async key => (await api('/gruppen')).find(g => g.fz.length > 1 && g.fz.some(f => f.key === key));
  const addWagon = async w => {
    const gr = await gruppeVon('w' + w.id); if (gr) return addGruppe(gr);
    if (d.wagons.some(e => e.id === w.id && !e.lok)) { toast('Wagen ist schon im Zug', true); return; }
    if (w.offene_schaeden) {
      const dm = await api(`/wagons/${w.id}/damages`); const open = dm.filter(x => x.status === 'offen');
      if (!confirm(`⚠ Wagen ${fmtN(w.nummer)} hat offene Schäden:\n\n${open.map(x => `• ${x.code ? x.code + ' ' : ''}${x.text} (${x.created_by})`).join('\n')}\n\nTrotzdem in den Zug einstellen?`)) return;
    }
    WAG[w.id] = w; d.wagons.push({ id: w.id, lad: 0, abst: {} }); drawTable(); sched(); $('#wres').innerHTML = ''; $('#wq').value = '';
  };
  if (RO) return;
  let wt; $('#wq').oninput = () => { clearTimeout(wt); wt = setTimeout(() => run(async () => { const q = $('#wq').value.trim(); if (!q) { $('#wres').innerHTML = ''; return; } const [ws0, gr0] = await Promise.all([api('/wagons?search=' + encodeURIComponent(q)), api('/gruppen')]); const qd = digits(q), ql = q.toLowerCase(); const lk0 = locos.filter(l => (qd && l.nummer.includes(qd)) || (l.name || '').toLowerCase().includes(ql) || 'lok'.startsWith(ql)), tr = new Set([...ws0.map(w => 'w' + w.id), ...lk0.map(l => 'l' + l.id)]), gm = gr0.filter(g => g.fz.length > 1), gk = new Set(gm.flatMap(g => g.fz.map(f => f.key))); const gs = gm.filter(g => g.name.toLowerCase().includes(ql) || g.fz.some(f => tr.has(f.key))).slice(0, 8), lk = lk0.filter(l => !gk.has('l' + l.id)).slice(0, 6), ws = ws0.filter(w => !gk.has('w' + w.id)); $('#wres').innerHTML = gs.map((g, i) => `<div class="res" style="padding:6px"><button class="sm adg" data-i="${i}">Hinzufügen</button> <button class="sm sec adg" data-i="${i}" data-um="1">Gedreht</button> <span class="badge">Gruppe</span> <b>${esc(g.name)}</b> · ${g.fz.length} Fahrzeuge · ${fmtN(g.fz[0].nummer)} … ${fmtN(g.fz[g.fz.length - 1].nummer)} ${g.fz.some(f => f.schaeden) ? '<span class="badge red">⚠ offene Schäden</span>' : ''}</div>`).join('') + lk.map(l => `<div class="res" style="padding:6px"><button class="sm adl" data-id="${l.id}">Als Lok im Schlepp</button> <span class="badge">Lok</span> ${l.name ? esc(l.name) + ' · ' : ''}${fmtN(l.nummer)} · ${l.achsen ?? '?'} Achsen · ${fmtDe(l.gewicht)} t</div>`).join('') + (ws.length ? ws.slice(0, 12).map(w => `<div class="res" style="padding:6px"><button class="sm ad" data-id="${w.id}">Hinzufügen</button> ${fmtN(w.nummer)} ${esc(w.gattung)} · ${w.achsen} Achsen · ${fmtDe(w.eigengewicht)} t ${w.offene_schaeden ? '<span class="badge red">⚠ offene Schäden</span>' : ''}</div>`).join('') : (lk.length || gs.length ? '' : `<p class="muted">Nicht gefunden. Mit „+ Neuer Wagen“ anlegen.</p>`)); $$('#wres .adg').forEach(b => b.onclick = () => run(() => addGruppe(gs[+b.dataset.i], !!b.dataset.um))); $$('#wres .adl').forEach(b => b.onclick = () => { const l = LOC[b.dataset.id]; if (d.wagons.some(e => e.lok && e.id === l.id)) { toast('Lok ist schon als Schlepp im Zug', true); return; } d.wagons.push({ id: l.id, lok: true, lad: 0, abst: {} }); drawTable(); sched(); $('#wres').innerHTML = ''; $('#wq').value = ''; }); $$('#wres .ad').forEach(b => b.onclick = () => addWagon(ws.find(w => w.id == b.dataset.id))); }), 250); };
  $('#wnew').onclick = () => wagonDialog(null, async nid => { if (nid) await run(async () => addWagon(await api('/wagons/' + nid))); }, digits($('#wq').value).length >= 6 ? digits($('#wq').value) : '', addWagon);
}

boot();


// ================= Tabelleneditor (Admin): CSV-Import & Tabellenansicht =================
let TAB = null, TABK = 0;
async function openTable(kind, csvText) {
  const r = kind === 'csv' ? await api('/admin/wagons/parse', { method: 'POST', body: { csv: csvText } }) : await api('/admin/wagons/table');
  TAB = { kind, spalten: r.spalten, ignored: r.ignorierte_spalten || [], rows: r.rows.map(x => ({ ...x, _k: ++TABK })), mark: new Set(), filt: 'alle', q: '', seq: 0 };
  location.hash = '#/tabelle'; render();
}
function tabelleView(app) {
  if (!TAB || ME.role !== 'admin') { location.hash = '#/wagen'; return; }
  const T = TAB, S = T.spalten, LIM = 300;
  const strip = r => { const o = { ...r }; delete o._k; delete o._r; return o; };
  const st = r => (r._r ? r._r.status : '…');
  const blank = () => ({ ...Object.fromEntries(S.map(c => [c.db, ''])), scheibe: 'nein', einloesig: 'nein', hb_art: '', _k: ++TABK });
  const HBL = { '': 'keine', boden: 'bodenbedienbar', buehne: 'bühnenbedient' };
  app.innerHTML = layout('wagen', `<h1>${T.kind === 'csv' ? 'CSV-Import' : 'Tabellenansicht Wagen'}</h1>
   <div class="card">
    ${T.ignored.length ? `<div class="warn">Unbekannte Spalten werden ignoriert: ${esc(T.ignored.join(', '))}</div>` : ''}
    <div class="row" style="margin-bottom:8px"><span id="cnt"></span><span class="sp"></span>
     ${[['alle', 'Alle'], ['neu', 'Neu'], ['geändert', 'Geändert'], ['fehler', 'Fehler']].map(([k, l]) => `<button class="sm sec ft" data-f="${k}">${l}</button>`).join('')}
     <input id="tq" placeholder="Filter (Nummer, Gattung …)" style="max-width:220px"></div>
    <div class="row" style="margin-bottom:8px"><b>Markierte (<span id="mk">0</span>):</b>
     <select id="bf" style="max-width:220px">${S.filter(c => c.db !== 'nummer').map(c => `<option value="${c.db}">${c.name}</option>`).join('')}</select><span id="bv"></span>
     <button class="sm" id="bset">Setzen</button><button class="sm sec" id="brm">Aus Liste entfernen</button><span class="sp"></span>
     <button class="sm sec" id="add">+ Zeile</button><button class="sm sec" id="dl">Korrigierte CSV laden</button></div>
    <div class="row"><button id="apply">Übernehmen</button><button class="sec" id="cancel">Verwerfen</button><span class="muted">Es wird nichts gelöscht; Schäden bleiben unberührt. Nur gültige neue/geänderte Zeilen werden übernommen.</span></div>
   </div>
   <div class="card tablew" id="tb" style="max-height:62vh;overflow:auto"></div>`);
  const cellHtml = (r, c) => {
    const v = r[c.db] ?? '', cls = `tc${r._r && r._r.geaendert && r._r.geaendert.includes(c.db) ? ' chg' : ''}`;
    if (c.opt) return `<select class="${cls}" data-db="${c.db}">${c.opt.map(o => `<option value="${o}" ${String(v) === o ? 'selected' : ''}>${c.db === 'hb_art' ? HBL[o] : (o || '–')}</option>`).join('')}</select>`;
    const w = c.db === 'nummer' ? 150 : c.db === 'bemerkung' ? 200 : c.t === 'txt' ? 90 : c.db === 'bremsart' ? 120 : 70;
    return `<input class="${cls}" data-db="${c.db}" value="${esc(v)}" style="width:${w}px">`;
  };
  const stHtml = r => { const z = r._r; if (!z) return '<span class="muted">…</span>'; return z.status === 'fehler' ? `<span class="badge red">fehler</span><div class="err" style="font-size:12px;max-width:260px">${esc(z.fehler)}</div>` : `<span class="badge ${z.status === 'unverändert' ? '' : 'ok'}">${z.status}</span>${z.aenderungen.length ? `<div class="muted" style="font-size:12px;max-width:260px">${esc(z.aenderungen.join(' · '))}</div>` : ''}`; };
  const visible = () => T.rows.filter(r => (T.filt === 'alle' || st(r) === T.filt) && (!T.q || [r.nummer, r.gattung, r.bemerkung].join(' ').toLowerCase().includes(T.q)));
  const counts = () => { const c = { neu: 0, 'geändert': 0, 'unverändert': 0, fehler: 0 }; T.rows.forEach(r => { if (r._r) c[r._r.status]++; }); return c; };
  const upd = () => {
    const c = counts(), n = c.neu + c['geändert'];
    $('#cnt').innerHTML = `<b>${T.rows.length}</b> Zeilen · <b>${c.neu}</b> neu · <b>${c['geändert']}</b> geändert · ${c['unverändert']} unverändert · <b class="${c.fehler ? 'err' : ''}">${c.fehler}</b> Fehler`;
    $('#apply').textContent = `${n} Wagen übernehmen`; $('#apply').disabled = !n; $('#mk').textContent = T.mark.size;
    $$('.ft').forEach(b => b.classList.toggle('sec', b.dataset.f !== T.filt));
    $$('#tb tr[data-k]').forEach(tr => { const r = T.rows.find(x => x._k === +tr.dataset.k); if (!r) return; $('.st', tr).innerHTML = stHtml(r); $$('.tc', tr).forEach(i => i.classList.toggle('chg', !!(r._r && r._r.geaendert && r._r.geaendert.includes(i.dataset.db)))); });
  };
  const draw = () => {
    const rows = visible(), sh = rows.slice(0, LIM);
    $('#tb').innerHTML = `<table><tr><th><input type="checkbox" id="all"></th><th>Status</th>${S.map(c => `<th>${c.name}</th>`).join('')}</tr>${sh.map(r => `<tr data-k="${r._k}"><td><input type="checkbox" class="mkc" ${T.mark.has(r._k) ? 'checked' : ''}></td><td class="st" style="min-width:260px">${stHtml(r)}</td>${S.map(c => `<td>${cellHtml(r, c)}</td>`).join('')}</tr>`).join('')}</table>${rows.length > LIM ? `<p class="muted">${LIM} von ${rows.length} Zeilen angezeigt – Filter benutzen.</p>` : ''}`;
    upd();
  };
  let timer; const sched = () => { T.seq++; clearTimeout(timer); timer = setTimeout(check, 450); };
  const check = async () => {
    const seq = ++T.seq;
    try {
      const r = await api('/admin/wagons/check', { method: 'POST', body: { rows: T.rows.map(strip) } });
      if (seq !== T.seq) return; r.zeilen.forEach((z, i) => { T.rows[i]._r = z; }); upd();
    } catch (e) { toast(e.message, true); }
  };
  const bvDraw = () => { const c = S.find(x => x.db === $('#bf').value); $('#bv').innerHTML = c.opt ? `<select id="bval">${c.opt.map(o => `<option value="${o}">${c.db === 'hb_art' ? HBL[o] : (o || '(leer)')}</option>`).join('')}</select>` : '<input id="bval" style="width:140px" placeholder="Wert (leer = löschen)">'; };
  const tb = $('#tb');
  tb.oninput = tb.onchange = ev => {
    const el = ev.target, tr = el.closest('tr'); if (!tr) return;
    if (el.id === 'all') { visible().slice(0, LIM).forEach(x => el.checked ? T.mark.add(x._k) : T.mark.delete(x._k)); $$('.mkc', tb).forEach(k => k.checked = el.checked); $('#mk').textContent = T.mark.size; return; }
    const r = T.rows.find(x => x._k === +tr.dataset.k); if (!r) return;
    if (el.classList.contains('tc')) { r[el.dataset.db] = el.value; sched(); }
    else if (el.classList.contains('mkc')) { el.checked ? T.mark.add(r._k) : T.mark.delete(r._k); $('#mk').textContent = T.mark.size; }
  };
  $$('.ft').forEach(b => b.onclick = () => { T.filt = b.dataset.f; draw(); });
  $('#tq').oninput = e => { T.q = e.target.value.toLowerCase(); draw(); };
  $('#bf').onchange = bvDraw; bvDraw();
  $('#bset').onclick = () => { if (!T.mark.size) return toast('Keine Zeilen markiert', true); const db = $('#bf').value, v = $('#bval').value; T.rows.forEach(r => { if (T.mark.has(r._k)) r[db] = v; }); draw(); sched(); };
  $('#brm').onclick = () => { if (!T.mark.size) return; T.rows = T.rows.filter(r => !T.mark.has(r._k)); T.mark.clear(); draw(); sched(); };
  $('#add').onclick = () => { T.rows.push(blank()); T.filt = 'alle'; T.q = ''; $('#tq').value = ''; draw(); $('#tb').scrollTop = 1e9; sched(); };
  $('#dl').onclick = () => {
    const q = v => /[;"\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    const lines = [S.map(c => c.name).join(';'), ...T.rows.map(r => S.map(c => q(String(r[c.db] ?? ''))).join(';'))];
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })); a.download = 'wagen-korrigiert.csv'; a.click();
  };
  $('#cancel').onclick = () => { if (confirm('Änderungen verwerfen?')) { TAB = null; location.hash = '#/wagen'; } };
  $('#apply').onclick = () => run(async () => {
    const rows = T.rows.filter(r => r._r && (r._r.status === 'neu' || r._r.status === 'geändert')).map(strip);
    if (!confirm(`${rows.length} Wagen in die Datenbank übernehmen?`)) return;
    const x = await api('/admin/wagons/apply', { method: 'POST', body: { rows } });
    TAB = null; toast(`${x.uebernommen} Wagen übernommen`); location.hash = '#/wagen';
  });
  draw(); check();
}
