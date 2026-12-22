// Service Worker: App-Hülle und Schadkatalog offline verfügbar. API-Aufrufe gehen immer ans Netz.
const V = 'wl-v22';
const SHELL = ['/', '/app.js', '/gruppen.js', '/abstellplan.js', '/style.css', '/manifest.json', '/icon-192.png', '/catalog/catalog.json'];
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api/')) return;
  if (u.pathname.startsWith('/catalog/')) { // Katalog: Cache zuerst
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(n => { const c = n.clone(); caches.open(V).then(ca => ca.put(e.request, c)); return n; })));
    return;
  }
  e.respondWith(fetch(e.request).then(n => { if (n.status === 200) { const c = n.clone(); caches.open(V).then(ca => ca.put(e.request, c)); } return n; }).catch(() => caches.match(e.request)));
});
