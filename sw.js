const CACHE='saliste-v13';
const SHELL=['./','index.html','style.css?v=13','app.mjs?v=13','catalog.mjs?v=13','events.json','exchange.json','manifest.webmanifest','assets/icon-192.png','assets/icon-512.png','assets/icon-180.png'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('saliste-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
 const req=event.request;
 if(req.method!=='GET'||new URL(req.url).origin!==self.location.origin)return;
 // Version checks must never return an offline or stale cached release.
 if(new URL(req.url).pathname.endsWith('/version.json')){event.respondWith(fetch(req,{cache:'no-store'}));return;}
 // Always try the network first. Offline copies retain their original review date.
 event.respondWith(fetch(req).then(res=>{if(res.ok){const copy=res.clone();event.waitUntil(caches.open(CACHE).then(c=>c.put(req,copy)))}return res}).catch(async()=>{const found=await caches.match(req);if(found)return found;if(req.mode==='navigate')return caches.match('index.html');return Response.error()}));
});

self.addEventListener('message',event=>{if(event.data?.type==='SKIP_WAITING')self.skipWaiting()});
