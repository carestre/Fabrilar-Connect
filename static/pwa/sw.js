// PWA Fabrilar Connect: cache exclusivo de elementos públicos de presentación.
const CACHE = 'fabrilar-pwa-shell-v1';
const PUBLIC = ['/static/pwa/offline.html','/static/pwa/icon-192.png','/static/pwa/icon-512.png'];
self.addEventListener('install', event => {event.waitUntil(caches.open(CACHE).then(c=>c.addAll(PUBLIC)));self.skipWaiting();});
self.addEventListener('activate', event => {event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('fabrilar-pwa-shell-')&&k!==CACHE).map(k=>caches.delete(k)))));self.clients.claim();});
self.addEventListener('fetch', event => {
 const r=event.request;
 if(r.method!=='GET'||new URL(r.url).origin!==self.location.origin) return;
 if(r.mode==='navigate') {
   event.respondWith(fetch(r,{cache:'no-store'}).catch(()=>caches.match('/static/pwa/offline.html')));
 }
 // Nunca almacenar HTML autenticado, consultas, PDF, Excel ni respuestas de API.
});
