// Cache app shell only; never cache API data as current.
const CACHE='studyspot-shell-v21';
const SHELL=['/','/assets/styles.css?v=20270101d','/assets/app.js?v=20270101d','/manifest.webmanifest','/assets/icons/icon-192.png','/assets/icons/icon-512.png'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('studyspot-shell-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{const u=new URL(event.request.url);if(event.request.method!=='GET'||u.origin!==self.location.origin||!SHELL.includes(u.pathname+u.search))return;event.respondWith(fetch(event.request).catch(()=>caches.match(event.request)));});
