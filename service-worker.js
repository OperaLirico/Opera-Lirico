/* Only cache the public site's own assets. Never serve a stale call before trying the network. */
const CACHE='vocal-italia-v67';
const CATALOG='operalab-catalog-v1';
const SHELL=['./','./index.html','./styles.css?v=ux20','./taste-home.css?v=1.14',
 './assets/site-system.css?v=edition4','./assets/opportunity-discovery.css?v=edition3',
 './assets/scala-1779.jpg','./assets/reddit-sans.woff2','./assets/teatro.webp','./assets/operalab-sc.woff2','./assets/loggia.svg',
 './assets/role-practice.js?v=1','./score-study.js?v=5','./app.js?v=edition17','./app.js?v=edition18','./edition.js?v=9','./deadline-calendar.js?v=2',
 './edition.js?v=10','./edition.js?v=11','./edition.js?v=12','./edition.js?v=13','./edition.js?v=14','./assets/home-stage.js?v=3',
 './site-config.js?v=1','./subscribe.js?v=1','./social-submit.js?v=1','./manifest.webmanifest','./icon.svg'];
self.addEventListener('install',event=>event.waitUntil(
  caches.open(CACHE).then(cache=>cache.addAll(SHELL)).then(()=>self.skipWaiting())
));
self.addEventListener('activate',event=>event.waitUntil(
  caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('vocal-italia-') && k!==CACHE).map(k=>caches.delete(k))))
    .then(()=>self.clients.claim())
));
function offlineJSON(saved){
  return new Response(saved.body,{headers:{'Content-Type':'application/json; charset=utf-8','X-OperaLab-Cache':'offline','Cache-Control':'no-store'}});
}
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
    return offlineJSON(saved);
  }
}
self.addEventListener('fetch',event=>{
  const request=event.request;
  if(request.method!=='GET'||!request.url.startsWith(self.registration.scope))return;
  const path=new URL(request.url).pathname;
  // Don't pin a retired QR image or obsolete search index in the offline cache.
  if (/\/(?:wechat-contact\.(png|jpe?g)|sitemap\.xml|robots\.txt)$/i.test(path)) return;
  if(path.endsWith('/data/opportunities.json')||path.endsWith('/data/masterclasses.json')){
    event.respondWith(fetchCatalog(request));
    return;
  }
  if(request.mode!=='navigate'&&!/\.(?:json|css|js|webp|png|jpg|svg|woff2|webmanifest|html)$/.test(path))return;
  event.respondWith((async()=>{
    const cache=await caches.open(CACHE);
    async function fallback(error){
      const saved=await cache.match(request);
      if(!saved)return error;
      return path.endsWith('.json') ? offlineJSON(saved) : saved;
    }
    try{
      const response=await fetch(request,{cache:'no-store'});
      if(!response.ok)return fallback(response);
      if(!response.redirected && response.status===200){
        await cache.put(request,response.clone()).catch(()=>{});
      }
      return response;
    } catch {
      return fallback(Response.error());
    }
  })());
});
self.addEventListener('message',event=>{if(event.data==='skip-waiting')self.skipWaiting();});
