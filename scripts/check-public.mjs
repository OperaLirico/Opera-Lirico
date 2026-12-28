// Check the artifact, including every public detail, before handing it to Pages.
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import assert from 'node:assert/strict';
import { base, music } from './public-catalog.mjs';
const dir=process.env.PUBLIC_DIR||'_site';
const read=p=>readFileSync(join(dir,p),'utf8');
assert(!existsSync(join(dir,'.github')), 'Review data must remain outside the public directory');
assert(read('index.html').includes('score-study.js') && read('score-study.js').includes('openScoreStudy'));
const plates=JSON.parse(readFileSync('research/anatomy-plates.json','utf8'));
assert.deepEqual(readdirSync(join(dir,'assets/anatomy')).sort(),Object.keys(plates).sort(),'Unregistered anatomy image');
for (const file of ['index.html','voice-anatomy.html','larynx-mechanism.html','voice-lab.html',
                    'assets/voice-study.js','assets/voice-index.js','assets/voice-study.css']) {
  assert.doesNotMatch(read(file),/小测|测验|quiz|glottis-[a-z]+[.]jpg|larynx-[a-z-]+[.]png/i,file);
}
const study=JSON.parse(read('data/study/index.json'));
const core=JSON.parse(read('data/repertoire.json')).items;
const source=JSON.parse(readFileSync('data/repertoire.json','utf8')).items;
const readerLinks=new Map();
const sample=study.editions.find(s=>s.id==='loc-2023821331-millard');
assert(sample && (sample.handout?.length===6 || sample.phrases.length>0), 'Missing public reading sample');
readerLinks.set(base,'#music-library/'+sample.id+'/1/'+sample.sha256);
for (const item of core.filter(i=>i.studyId)) {
  const edition=study.editions.find(e=>e.id===item.studyId);
  const row=music(source.find(s=>s.studyId===item.studyId));
  const detail=base+'music/'+row.id+'/';
  assert(!readerLinks.has(detail) && item.score.rights_status==='public_domain_verified',item.title);
  readerLinks.set(detail,'#music-library/'+item.studyId+'/1/'+item.scoreSha256);
  assert(edition && edition.sha256===item.scoreSha256 && edition.pages.length===item.scorePages,item.title);
  assert(edition.pages.every(p=>existsSync(join(dir,p.image))),item.title);
  assert(!('review' in edition || 'questions' in edition || 'rights' in edition),item.title);
}
for (const item of core.filter(i=>i.downloadUrl)) {
  assert.equal(item.score.file_url,base+item.downloadUrl,item.title);
  assert(existsSync(join(dir,item.downloadUrl)),item.title);
}
assert(read('404.html').includes('<base href="'+base+'">'));
assert(read('robots.txt').includes('Disallow: '+new URL(base).pathname+'api/'));
const xml=read('sitemap.xml');
const urls=[...xml.matchAll(/<loc>(.*?)<\/loc>/g)].map(m=>m[1]);
const published=new Set(urls);
assert.equal(urls.length,published.size);
for (const path of ['','directory/','music/','schools/','courses/','theatres/','calls/','study/lagrima/']) assert(published.has(base+path),path);
for(const file of ['ops-dashboard','scripts','tests','data/masterclass_candidates.json','data/repertoire_candidates.json','data/italy_official_page_reviews.json','.git'])assert(!existsSync(join(dir,file)),file);
assert.match(read('privacy.html'),/noindex/);
assert.match(read('404.html'),/noindex/);
assert(read('robots.txt').includes('Sitemap: '+base+'sitemap.xml'));
const links=new Map(),types={};
for(const url of urls){
  assert(url.startsWith(base)&&!/[?#]/.test(url)&&!url.endsWith('index.html'),url);
  const html=read(url.slice(base.length)+(url.endsWith('/')?'index.html':''));
  for(const token of ['<title>','<meta name="description"','<link rel="canonical"','<h1','property="og:title"','property="og:image"','application/ld+json','assets/contact.js']){
    assert.equal(html.split(token).length,2,url+' '+token);
  }
  assert(html.includes('rel="canonical" href="'+url+'"') && !html.includes('noindex'),url);
  assert(!html.includes('wechat-contact.jpg') && html.includes('content="'+base+'og-image.png"'),url);
  const graph=JSON.parse(html.match(/<script type="application\/ld\+json">(.+?)<\/script>/)[1])['@graph'];
  assert(graph.some(n=>n['@type']==='WebPage'&&n.url===url));
  for (const n of graph){
    types[n['@type']]=(types[n['@type']]||0)+1;
    if(n['@type']==='Event')assert(n.location.name && Number.isFinite(Date.parse(n.startDate)) && n.url===url);
  }
  const internal=[];
  const readers=[];
  for(const [,value] of html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,'').matchAll(/\s(?:src|href)="([^"]+)"/g)){
    const ref=new URL(value.replaceAll('&amp;','&'),url);
    if (ref.hash.startsWith('#music-library/')) readers.push(ref.href);
    ref.search='';ref.hash='';
    if(!ref.href.startsWith(base))continue;
    const file=ref.href.slice(base.length);
    assert(existsSync(join(dir,file,ref.href.endsWith('/')?'index.html':'')),url+' missing '+ref.href);
    if(published.has(ref.href))internal.push(ref.href);
  }
  assert.deepEqual(readers,readerLinks.has(url)?[base+readerLinks.get(url)]:[],url+' reader edition');
  readerLinks.delete(url);
  links.set(url,internal);
}
assert.equal(readerLinks.size,0,'Missing music detail pages');
const reached=new Set([base]);
for(const page of reached)for(const ref of links.get(page))reached.add(ref);
assert.deepEqual([...published].filter(u=>!reached.has(u)),[],'No orphan pages');
console.log('Public pages validated:',urls.length,types);
