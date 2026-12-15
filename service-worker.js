const CACHE='vocal-italia-v43';
const CATALOG='operalab-catalog-v1';
const SHELL=['./','./index.html','./styles.css','./hero-calls.css','./theme-wine.css','./taste-fix.css','./app.js','./deadline-calendar.js','./hero-calls.js','./site-config.js','./analytics.js','./structured-data.js','./manifest.webmanifest','./icon.svg'];
self.addEventListener('install',event=>event.waitUntil(
  caches.open(CACHE).then(cache=>cache.addAll(SHELL)).then(()=>self.skipWaiting())
));
self.addEventListener('activate',event=>event.waitUntil(
  caches.keys()
    .then(keys=>Promise.all(keys.filter(key=>key.startsWith('vocal-italia-')&&key!==CACHE).map(key=>caches.delete(key))))
    .then(()=>self.clients.claim())
));
// Same-origin assets change on every deploy, so the network is authoritative and the
// cache is only the offline fallback; a cached app.js must never mask a new release.
const freshFirst=(request,event)=>event.respondWith(
  fetch(request,{cache:'no-store'})
    .then(response=>{
      if(!response.ok)return caches.match(request).then(saved=>saved||response);
      const copy=response.clone();
      caches.open(CACHE).then(cache=>cache.put(request,copy)).catch(()=>{});
      return response;
    })
    .catch(()=>caches.match(request))
);
// The archive is roughly 800 KB, so it is served from cache first and refreshed in
// the background: the search opens instantly on a repeat visit, and the next visit
// already has the newer archive without the user waiting for the download again.
const cacheThenRefresh=(request,event)=>event.respondWith(
  caches.match(request).then(cached=>{
    const refresh=fetch(request,{cache:'no-store'})
      .then(response=>{
        const copy=response.clone();
        caches.open(CACHE).then(cache=>cache.put(request,copy)).catch(()=>{});
        return response;
      })
      .catch(()=>cached);
    return cached||refresh;
  })
);
// Never replace the last usable catalog with an error page or a partial response.
async function fetchCatalog(request){
  let response;
  try{
    response=await fetch(request,{cache:'no-store',signal:AbortSignal.timeout?.(10000)});
    if(!response.ok)throw new Error('Catalog unavailable');
    const data=await response.clone().json();
    if(!Array.isArray(data?.items)||!data.items.length||!data.items.every(item=>item?.id&&item.title)){
      throw new Error('Invalid catalog');
    }
    const copy=response.clone();
    await caches.open(CATALOG).then(cache=>cache.put(request,copy)).catch(()=>{});
    return response;
  }catch(error){
    const saved=await caches.open(CATALOG).then(cache=>cache.match(request)).catch(()=>null);
    if(!saved)return new Response('Catalog unavailable',{status:503});
    return new Response(saved.body,{headers:{'Content-Type':'application/json; charset=utf-8','X-OperaLab-Cache':'offline','Cache-Control':'no-store'}});
  }
}
self.addEventListener('fetch',event=>{
 const request=event.request;
 if(request.method!=='GET')return;
 const url=new URL(request.url);
 if(url.origin!==location.origin)return;
 const path=url.pathname;
 if(path.endsWith('/data/opportunities.json')||path.endsWith('/data/masterclasses.json')){
   event.respondWith(fetchCatalog(request));
 }else if(path.endsWith('/data/repertoire_archive.json')){
   cacheThenRefresh(request,event);
 }else if(path.endsWith('/data/sources.json')||path.endsWith('/data/repertoire.json')||path.endsWith('/data/conservatori.json')||path.endsWith('/data/conservatori_extra.json')||path.endsWith('/data/conservatori_zh.json')||path.endsWith('/data/conservatori_manual.json')||path.endsWith('/data/europe_institutions.json')||path.endsWith('/data/voice-structures.json')||path.endsWith('/research/evidence.json')){
   freshFirst(request,event);
 }else if(request.mode==='navigate'||path.endsWith('/index.html')||/\.(?:css|js)$/.test(path)){
   freshFirst(request,event);
 }else{
   event.respondWith(caches.match(request).then(cached=>cached||fetch(request).then(response=>{
     const copy=response.clone();
     caches.open(CACHE).then(cache=>cache.put(request,copy)).catch(()=>{});
     return response;
   })));
 }
});
self.addEventListener('message',event=>{if(event.data==='skip-waiting')self.skipWaiting();});
