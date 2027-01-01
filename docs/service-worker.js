// Versioned static preview shell; the original snapshot is not live occupancy data.
const CACHE='studyspot-pages-preview-v16';
const SHELL=['./','./index.html','./assets/styles.css?v=20270101e','./assets/local-data.js','./assets/app.js?v=20270101e','./manifest.webmanifest','./assets/icons/icon-192.png','./assets/icons/icon-512.png'].map(p=>new URL(p,self.registration.scope).href);
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('studyspot-pages-preview-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{if(e.request.method==='GET'&&SHELL.includes(e.request.url))e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)))});
