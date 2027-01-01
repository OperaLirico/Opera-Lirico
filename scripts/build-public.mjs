// Run from the repo root. The output directory must be new to avoid leaking old or private files.
import { readFileSync, writeFileSync, mkdirSync, readdirSync, cpSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { createHash } from 'node:crypto';
import { base, sourceBase, records, sections, listingFeed } from './public-catalog.mjs';

import { isGoogleProof } from './site-verification.mjs';

const production=process.argv.includes('--production');
const out=process.env.PUBLIC_DIR || '_site';
mkdirSync(out);
const read=file=>readFileSync(file,'utf8');
const put=(file,data)=>{const target=join(out,file);mkdirSync(dirname(target),{recursive:true});writeFileSync(target,data)};
// Copy anatomical illustrations separately. Retired mockups stay outside the release.
const copy=path=>cpSync(path,join(out,path),{recursive:true,filter:f=>
  f!=='assets/anatomy' && !f.split('/').some(s=>s.startsWith('.'))});
const plates=JSON.parse(read('research/anatomy-plates.json'));
for (const [file,expected] of Object.entries(plates)) {
  if (!/^Gray[0-9]+[.]png$/.test(file)) throw Error('Unsupported anatomy plate '+file);
  const bytes=readFileSync('assets/anatomy/'+file);
  if (createHash('sha256').update(bytes).digest('hex')!==expected) throw Error('Anatomy plate changed '+file);
  put('assets/anatomy/'+file,bytes);
}
const esc=s=>String(s??'').replace(/[<>"'&]/g,c=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','&':'&amp;'}[c]));
const jsonld=graph=>'<script type="application/ld+json">'+JSON.stringify({'@context':'https://schema.org','@graph':graph}).replaceAll('<','\\u003c')+'</script>';
const link=(href,label)=>`<a href="${esc(href)}">${esc(label)}</a>`;
const words=(...v)=>v.filter(Boolean).join(' · ');
const rootPath=path=>'../'.repeat(path.split('/').length-1);
const home=base+'#website', org=base+'#organization', image=base+'og-image.png';
const hashes={}, titles=new Set(), descriptions=new Set();
const raw=records(), rows=raw.filter(r=>!r.archived);
const route=r=>r.group+'/'+r.id+'/';
const strip=s=>s.replace(/<[^>]+>/g,'').trim();
const templatePaths=['','masterclasses.html','study/lagrima/','voice-anatomy.html','larynx-mechanism.html','voice-lab.html','privacy.html'];
for (const path of ['assets','study/lagrima','research/evidence.json','data/pdfs','data/scores',
   'manifest.webmanifest','og-image.png','og-image.svg','og-image-wine.svg','icon.svg',
   'app.js','score-study.js','data/study/index.json','edition.js','site-config.js','deadline-calendar.js','social-submit.js','subscribe.js','analytics.js','service-worker.js',
   ...readdirSync('.').filter(p=>/^[a-z0-9-]+\.css$/.test(p))]) copy(path);
for(const feed of ['conservatori','conservatori_zh','europe_institutions','repertoire','repertoire_archive','vocal_scores','voice-structures']) copy('data/'+feed+'.json');
for(const feed of ['opportunities','masterclasses','conservatori_manual']) put('data/'+feed+'.json',JSON.stringify(listingFeed(feed)));
// Publish only the validated index and its referenced page images. The review file stays outside _site.
for (const edition of JSON.parse(read('data/study/index.json')).editions) {
  for (const {image,sha256} of edition.pages) {
    if (!/^data\/study\/[a-z0-9-]+\.png$/.test(image) ||
        createHash('sha256').update(readFileSync(image)).digest('hex')!==sha256) throw Error('Unverified score page');
    copy(image);
  }
}
// Keep data, the strict local-PDF check and the error page in the same release.
const rebase = text => text.replaceAll(sourceBase,base);
if (base !== sourceBase) {
  put('app.js',rebase(read('app.js')));
  const repertoire=JSON.parse(read('data/repertoire.json'));
  for (const item of repertoire.items) {
    if (item.downloadUrl && item.score?.file_url === sourceBase+item.downloadUrl) {
      item.score.file_url=base+item.downloadUrl;
    }
  }
  put('data/repertoire.json',JSON.stringify(repertoire));
}
const robots=rebase(read('robots.txt')).replaceAll('Disallow: '+new URL(sourceBase).pathname,'Disallow: '+new URL(base).pathname);
put('robots.txt',production?robots:'User-agent: *\nDisallow: /\n');
put('404.html',rebase(read('404.html')));

// Only public site-verification values, never OAuth credentials, DNS secrets or API keys.
let verification='';
if(production){
  for(const [name,env] of Object.entries({'google-site-verification':'GOOGLE_SITE_VERIFICATION','msvalidate.01':'BING_SITE_VERIFICATION','baidu-site-verification':'BAIDU_SITE_VERIFICATION'})){
    const value=process.env[env];
    if(!value)continue;
    if(!/^[a-zA-Z0-9_=.-]{6,160}$/.test(value))throw Error('Invalid public verification tag for '+name);
    verification+=`<meta name="${name}" content="${value}">\n`;
  }
  for(const f of readdirSync('.')){
    if(isGoogleProof(f)||/^(BingSiteAuth\.xml|baidu_verify_[a-zA-Z0-9_-]+\.html)$/.test(f)){
      if(read(f).length>4096||/<(?:script|iframe|img|object|body)\b/i.test(read(f))) throw Error('Unexpected verification document');
      copy(f);
    }
  }
}

function head(path,title,description,crumbs,schema,noindex=false) {
  const url=base+path,root=rootPath(path);
  const graph=[];
  if(!path)graph.push({'@type':'Organization','@id':org,name:'OperaLab',url:base,logo:base+'assets/operalab-192.png'},
    {'@type':'WebSite','@id':home,name:'OperaLab',alternateName:['OperaLab.','OperaLab 声乐'],url:base,description,inLanguage:'zh-CN',publisher:{'@id':org}});
  const page={'@type':'WebPage','@id':url+'#page',name:title,url,description,inLanguage:'zh-CN',isPartOf:{'@id':home},image};
  graph.push(page);
  if(path){
    page.breadcrumb={'@id':url+'#breadcrumbs'};
    graph.push({'@type':'BreadcrumbList','@id':page.breadcrumb['@id'],itemListElement:[['OperaLab',''],...crumbs,[title.split('｜OperaLab')[0],path]].map(([name,p],i)=>({'@type':'ListItem',position:i+1,name,item:base+p}))});
  }
  if(schema){
    page.mainEntity={'@id':url+'#item'};
    graph.push({...schema,'@id':page.mainEntity['@id'],url,mainEntityOfPage:{'@id':page['@id']}});
  }
  const meta=(key,value)=>`<meta ${key.startsWith('og:')?'property':'name'}="${key}" content="${esc(value)}">`;
  const social={description,robots:production&&!noindex?'index,follow,max-image-preview:large':'noindex,follow',
    'og:type':schema?.['@type']==='Article'?'article':'website','og:locale':'zh_CN','og:site_name':'OperaLab',
    'og:title':title,'og:description':description,'og:url':url,'og:image':image,'og:image:secure_url':image,'og:image:type':'image/png',
    'og:image:width':1200,'og:image:height':630,'og:image:alt':'OperaLab · 声乐学习与歌剧舞台',
    'twitter:card':'summary_large_image','twitter:title':title,'twitter:description':description,'twitter:image':image};
  return `<title>${esc(title)}</title>
<link rel="canonical" href="${esc(url)}">
<link rel="icon" type="image/svg+xml" href="${root}icon.svg">
<link rel="apple-touch-icon" href="${root}assets/operalab-192.png">
<link rel="stylesheet" href="${root}assets/contact.css">
<script defer src="${root}assets/contact.js"></script>
${Object.entries(social).map(([k,v])=>meta(k,v)).join('\n')}
${!path?verification:''}${jsonld(graph)}`;
}

function emit(path,html,title,desc,crumbs=[],schema=null,noindex=false){
  const filename=path===''||path.endsWith('/')?path+'index.html':path;
  if(!noindex && (titles.has(title)||descriptions.has(desc)||!title||!desc))throw Error('Duplicate or empty metadata: '+path+' '+title);
  titles.add(title); descriptions.add(desc);
  const text=html.replace(/<head>([\s\S]*?)<\/head>/i,(_,h)=>'<head>'+h
    .replace(/<title>[\s\S]*?<\/title>|<meta (?:name|property)="(?:description|robots|og:[^"]+|twitter:[^"]+)"[^>]*>|<link rel="(?:canonical|icon|apple-touch-icon)"[^>]*>|<script type="application\/ld\+json">[\s\S]*?<\/script>/gi,'')
    .replace(/\n\s*\n/g,'\n')+head(path,title,desc,crumbs,schema,noindex)+'\n</head>');
  if ((text.match(/<h1\b/g)||[]).length!==1 || !text.includes('rel="canonical"')) throw Error('Invalid page: '+path);
  put(filename,text);
  if(!noindex)hashes[path]=createHash('sha256').update(text).digest('hex');
}

function list(group,root){
  return '<ul>'+rows.filter(r=>r.group===group).map(r=>`<li><a href="${root+route(r)}">${esc(r.title)}<small>${esc(words(r.category,r.deadline&&'报名截止 '+r.deadline.slice(0,10)))}</small></a></li>`).join('')+'</ul>';
}

for(const path of templatePaths){
  let html=read(path===''||path.endsWith('/')?path+'index.html':path);
  let title=strip(html.match(/<title>(.*?)<\/title>/)[1]).replace(/OperaLab\.$/,'OperaLab');
  const desc=html.match(/<meta name="description" content="([^"]+)"/)[1];
  let schema=null;
  if(!path){
    // Export dates only. A score recheck or a new Pages build is not a new edition.
    const audit = name => {
      const file = '.github/audits/'+name+'.json';
      return existsSync(file) ? JSON.parse(read(file)) : {};
    };
    const harvest = audit('vocal-score-harvest');
    const checked = audit('opportunity-quality-latest').generated_at;
    const additions = new Set(harvest.added || []);
    const published = JSON.parse(read('data/vocal_scores.json')).items.some(
      item => additions.has(item.editionId) && item.checked === harvest.run && item.score?.file_url
    );
    const dates = (published ? ' data-score-day="'+esc(harvest.run)+'"' : '') +
      (checked ? ' data-reviewed="'+esc(checked)+'"' : '');
    html=html.replace('id="boardUpdated"', 'id="boardUpdated"'+dates);
    const upcoming=rows.filter(r=>r.deadline).sort((a,b)=>a.deadline.localeCompare(b.deadline)).slice(0,5);
    const agenda=upcoming.map(r=>{
      const [y,m,d]=r.deadline.slice(0,10).split('-');
      return `<div class="agenda-row"><a href="${route(r)}"><time datetime="${esc(r.deadline)}"><b>${d}</b><span>${+m} 月</span><small>${y}</small></time><div class="agenda-copy"><div class="byline"><span>${esc(r.category)}</span></div><h3>${esc(r.title)}</h3></div></a></div>`;
    }).join('');
    html=html.replace('<p class="quiet">正在加载…</p>',agenda||'<p class="quiet">暂无近期截止项目。</p>')
      .replace('<strong>OperaLab.</strong>','<strong><a style="color:inherit;font:inherit" href="directory/" aria-label="OperaLab 全站目录">OperaLab.</a></strong>')
      .replace('<section id="calendar"', '<noscript><p>浏览'+link('directory/','所有试镜、比赛、院校和曲目')+'</p></noscript><section id="calendar"');
  } else if(path==='masterclasses.html') {
    html=html.replace('<div class="master-empty">正在载入官方课程信息…</div>',list('courses',''));
  } else if(path==='study/lagrima/'){
    html=html.replace(/<img src="s([2-5])\.png"/g,'<img loading="lazy" decoding="async" src="s$1.png"');
    schema={'@type':'Article',headline:title,description:desc,author:{'@type':'Organization',name:'OperaLab',url:base},image:base+path+'s1.png',inLanguage:'zh-CN'};
  } else if(path==='voice-anatomy.html')title='歌唱发声解剖｜OperaLab';
  emit(path,html,title,desc,[],schema,path==='privacy.html');
}

function page(path,title,sub,content,desc,crumbs=[],schema=null,noindex=false){
  const root=rootPath(path);
  const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="${root}assets/site-system.css"><link rel="stylesheet" href="${root}assets/directory.css"></head>
<body class="ol-index"><header><a href="${root}"><img width="29" height="31" alt="" src="${root}assets/loggia.svg">OperaLab.</a></header>
<main><nav aria-label="当前位置">${[['首页',''],...crumbs].map(([n,p])=>link(root+p,n)).join('<span aria-hidden="true">/</span>')}</nav>
<p class="sub">${esc(sub)}</p><h1>${esc(title)}</h1>${content}</main>
<footer><nav aria-label="页脚导航">${link(root,'首页')}${link(root+'directory/','全站目录')}${link(root+'privacy.html','隐私说明')}</nav></footer></body></html>`;
  emit(path,html,title+'｜OperaLab',desc.slice(0,155),crumbs,schema,noindex);
}
const directory=['全站目录','directory/'];
page('directory/','古典音乐学习与舞台机会','OperaLab',
  '<ul>'+Object.entries(sections).map(([s,[n]])=>'<li>'+link('../'+s+'/',n)+'</li>').join('')+
  '<li>'+link('../study/lagrima/','读谱手记 · 偷洒一滴泪')+'</li><li>'+link('../voice-anatomy.html','歌唱发声解剖')+'</li></ul>',
  'OperaLab 全站目录。按栏目查找欧洲歌剧试镜、钢琴与声乐比赛、剧院艺术指导、合作钢琴、意大利音乐学院、大师班、歌剧乐谱、读谱手记和发声解剖。');
for(const [group,[name,target,en]] of Object.entries(sections)){
  page(group+'/',name,en,link('../'+target,'打开互动查询')+list(group,'../'),words(name,en,'OperaLab 分类目录',rows.filter(r=>r.group===group).slice(0,3).map(r=>r.title).join('、')),[directory]);
}
for(const r of raw){
  const [name,,en]=sections[r.group];
  const facts=r.facts.filter(([k,v])=>v).map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('');
  const links=new Map();
  for(const [label,u] of r.links){
    if(!u)continue;
    if(typeof u!=='string' || !URL.canParse(u,base))continue;
    const target=new URL(u,base);
    if(target.protocol!=='https:'||target.username||target.password||links.has(target.href))continue;
    links.set(target.href,label);
  }
  const sourceLinks=[...links].map(([url,label])=>link(url.startsWith(base)?'../../'+url.slice(base.length):url,label)).join('');
  page(route(r),r.title,words(en,r.category),`<dl>${facts}</dl><p>${esc(r.note)}</p><nav class="sources" aria-label="查阅资料">${sourceLinks}</nav>`,
    r.summary,[directory,[name,r.group+'/']],r.schema,r.archived);
}
const paths=Object.keys(hashes).sort();
if(paths.length>50000)throw Error('Split the sitemap before exceeding the URL limit');
put('sitemap.xml','<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+
  (production?paths.map(p=>'  <url><loc>'+esc(base+p)+'</loc></url>').join('\n'):'')+'\n</urlset>\n');
if(production){
  mkdirSync('.search-state',{recursive:true});
  writeFileSync('.search-state/current.json',JSON.stringify(hashes));
}
console.log({production,publicURLs:paths.length,detailPages:rows.length,sections:Object.fromEntries(Object.keys(sections).map(k=>[k,rows.filter(r=>r.group===k).length]))});
