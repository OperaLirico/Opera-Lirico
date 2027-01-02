/* Shared, browser-local application list. No personal data in feed requests. */
(typeof window === 'undefined' ? module.exports : window).Opera = (() => {
  'use strict';
  const $ = sel => document.querySelector(sel);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const key = 'operalab.applications.v1';
  const stages = ['已收藏', '准备中', '已提交', '已结束'];
  const tasks = ['核对资格和截止时间','确认曲目与考试安排','备齐简章要求的材料','提交后保存回执'];
  const catalog = new Map();
  const cities = {Siena:'锡耶纳',Vicenza:'维琴察',Trentino:'特伦蒂诺',Campobasso:'坎波巴索',Saluzzo:'萨卢佐',Lucca:'卢卡',Pesaro:'佩萨罗',Milano:'米兰',Genova:'热那亚',Spoleto:'斯波莱托',Verona:'维罗纳','Nardò':'纳尔多',
    Perugia:'佩鲁贾',Sanguinetto:'桑圭内托',Castelfiorentino:'卡斯泰尔菲奥伦蒂诺',Gorizia:'戈里齐亚',Breno:'布雷诺',Osimo:'奥西莫',Firenze:'佛罗伦萨',
    Busseto:'布塞托',Monopoli:'莫诺波利',Roma:'罗马',Torino:'都灵',Parma:'帕尔马',Italia:'意大利',Italy:'意大利'};
  const categories = {choir:'合唱团',opera_role:'试镜',music_competition:'比赛',vocal_competition:'比赛',concert_performance:'演出',
    young_artist:'培训',academy:'培训',master:'大师班',conservatory_admission:'招生'};
  const canon = val=>String(val||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
  const translated = place=>Object.entries(cities).filter(([city])=>canon(place).includes(canon(city))).map(([,name])=>name).join(' ');
  // Keep directory matches separate from applications and their calendar.
  const places = {
    ...cities, Kassel:'卡塞尔', Grassau:'格拉绍', 'La Réole':'拉雷奥勒', 'Great Elm':'大埃尔姆', Rome:'罗马', Milan:'米兰', Bologna:'博洛尼亚', Venezia:'威尼斯', Napoli:'那不勒斯',
    Florence:'佛罗伦萨', Venice:'威尼斯', Turin:'都灵', Genoa:'热那亚', Naples:'那不勒斯',
    Dijon:'第戎', Nancy:'南锡', Kronberg:'克龙贝格', 'Maisons-Laffitte':'迈松拉菲特',
    Paris:'巴黎', Lyon:'里昂', Berlin:'柏林', Wien:'维也纳', Vienna:'维也纳', Linz:'林茨', Stuttgart:'斯图加特', Salzburg:'萨尔茨堡',
    München:'慕尼黑', Munich:'慕尼黑', Leipzig:'莱比锡', Köln:'科隆', London:'伦敦',
    Madrid:'马德里', Barcelona:'巴塞罗那', Amsterdam:'阿姆斯特丹', Brussels:'布鲁塞尔',
    Dublin:'都柏林', Prague:'布拉格', Copenhagen:'哥本哈根', Helsinki:'赫尔辛基', Zürich:'苏黎世'
  };
  const names = new Map(Object.entries(places).map(([key,name])=>[canon(key),name]));
  function cityNames(city) {
    const name=names.get(canon(city))||city;
    return [name,...Object.keys(places).filter(key=>places[key]===name)].join(' ');
  }
  const countries = {
    IT:'意大利 Italia Italy Italien Italie', DE:'德国 Deutschland Germany Allemagne Germania',
    AT:'奥地利 Österreich Oesterreich Austria Autriche', FR:'法国 France Frankreich Francia',
    GB:'英国 United Kingdom UK Great Britain England Royaume-Uni Großbritannien Regno Unito'
  };
  function coursePlace(x){
    return [countries[x.country||'IT'],cityNames(x.city||'')].filter(Boolean).join(' ');
  }
  const synonyms = {
    soprano:'女高音', mezzosoprano:'女中音', contralto:'女低音', countertenor:'假声男高音',
    tenor:'男高音', tenore:'男高音', baritono:'男中音', baritone:'男中音', bass:'男低音', basso:'男低音',
    auditions:'试镜', audizioni:'试镜', audizione:'试镜', casting:'试镜', audition:'试镜',
    concours:'比赛', wettbewerb:'比赛', vorsingen:'试镜', recrutement:'招聘',job:'招聘',jobs:'招聘',stellenangebote:'招聘',高校:'院校',
    competition:'比赛', concorso:'比赛', masterclass:'大师班', masterclasses:'大师班', choir:'合唱团',
    biennio:'硕士',triennio:'本科',bachelor:'本科',研究生:'硕士'
  };
  function termsFor(query) {
    return canon(auditionText(query)).replace(/(德国|法国|英国|奥地利|意大利|西班牙|荷兰|瑞士|俄罗斯)(?=[一-龥])/g,'$1 ').replace(/\bmezzo[ -]soprano\b/g,'mezzosoprano')
      .replace(/(大师班|女高音|女中音|女低音|假声男高音|男高音|男中音|男低音|比赛|试镜|合唱团|院校|音乐学院|招聘|高校|招生|免费|本科|硕士|研究生)/g,' $1 ')
      .split(/\s+/).filter(Boolean).map(t=>Object.hasOwn(synonyms,t)?synonyms[t]:t);
  }
  function matchesTerms(entry,terms){
    return terms.every(t=>{
      if(t==='免费')return entry.feeEur===0||/免费/.test(entry.feeLabel||'');
      if(['女高音','女中音','女低音','男高音','男中音','男低音','假声男高音'].includes(t)&&entry.voices?.length)
        return entry.voices.includes(t)||entry.voiceTypes?.includes('all_voices');
      return entry.search.includes(t);
    });
  }
  let directory=[];
  function setDirectory(items){
    directory=items;
    if($('#query')?.value)diary();
  }
  function programStatus(program, today=localDay(program)){
    const {application_open_date:from,application_deadline_date:to}=program;
    if(!validDate(from)||!validDate(to)||from>to)return '已开设 · 申请时间请查院校官网';
    if(program.confirmation_required&&today<=to)return '报名时间待确认 · 请查看院校最新公告';
    const state=today<from?'预告':today>to?'本轮已截止':'报名期内，请核对官网';
    return [state,program.intake,'入学考试报名 '+from+' 至 '+to+'（当地日期）'].filter(Boolean).join(' · ');
  }
  function directoryMatches(rows,terms,id,filter=selectedSubject){
    if(!terms.length&&!id)return [];
    if(id&&filter&&filter!==id)return [];
    const discipline=id||filter;
    if(!discipline&&!terms.some(t=>t==='本科'||t==='硕士'))return rows.filter(r=>matchesTerms(r,terms));
    // All constraints must describe a single programme, never two courses at the same school.
    return rows.flatMap(r=>{
      const courses=(r.programs||[]).filter(p=>fits(p,discipline)&&
        matchesTerms({search:r.search+' '+canon(p.title)},terms));
      if(!courses.length)return [];
      const labels=[...new Set(courses.map(p=>p.title.split('（')[0]))];
      return [{...r,label:'已开设 · '+labels.join('、')}];
    });
  }
  function showDirectory(terms,id){
    const target=$('#directoryHits');
    if(!target)return 0;
    const results=group?[]:directoryMatches(directory,terms,id);
    target.hidden=!results.length;
    const link=r=>'<a href="'+esc(r.path)+'"><span>'+esc(r.label)+'</span><strong>'+esc(r.title)+'</strong></a>';
    target.innerHTML=results.length?'<h3>院校目录 · '+results.length+'</h3><p>开设专业不代表正在招生。点开院校查看课程与招生简章。</p>'+
      results.slice(0,3).map(link).join('')+(results.length>3?'<details><summary>另有 '+(results.length-3)+' 条院校资料</summary>'+
      results.slice(3).map(link).join('')+'</details>':''):'';
    return results.length;
  }
  const marker = '<svg aria-hidden="true" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M5.5 4a1.5 1.5 0 0 1 1.5-1.5h10A1.5 1.5 0 0 1 18.5 4v17L12 16.8 5.5 21Z"/></svg>';
  let memory = false, saved = typeof document === 'undefined' ? new Map() : read(), noticeTimer;
  function read() {
    try {
      const entries = JSON.parse(localStorage.getItem(key) || '[]');
      return new Map(entries.filter(pair => Array.isArray(pair) && typeof pair[0] === 'string'
        && typeof pair[1]?.title === 'string' && Array.isArray(pair[1].checks) && stages.includes(pair[1].stage)));
    } catch { memory = true; return new Map(); }
  }
  // Treat imports as untrusted data. Only reconstruct local progress, never URLs or markup.
  function planEntries(items) {
    if (!Array.isArray(items) || items.length > 2000) throw Error('items');
    const result = new Map();
    for (const pair of items) {
      if (!Array.isArray(pair) || pair.length !== 2) throw Error('entry');
      const [id, info] = pair;
      if (typeof id !== 'string' || !/^(?:call|course|school):[a-zA-Z0-9._-]{1,256}$/.test(id)
        || result.has(id) || typeof info?.title !== 'string' || !info.title.trim()
        || info.title.length > 1000 || !stages.includes(info.stage) || !Array.isArray(info.checks)
        || info.checks.length > tasks.length || new Set(info.checks).size !== info.checks.length
        || !info.checks.every(i=>Number.isInteger(i) && i>=0 && i<tasks.length)) throw Error('fields');
      result.set(id, {title:info.title,stage:info.stage,checks:[...info.checks]});
    }
    return result;
  }
  function parseBackup(text) {
    const file = JSON.parse(text);
    if (file?.format !== 'operalab.applications' || file.version !== 1) throw Error('format');
    return planEntries(file.items);
  }
  function backupText(list) {
    return JSON.stringify({format:'operalab.applications',version:1,items:[...planEntries([...list])]});
  }
  function importBookmarks() {
    if(memory || saved.size) return;
    try {
      if(localStorage.getItem(key)!==null)return;
      const previous=JSON.parse(localStorage.getItem('operaSaved')||'[]');
      if(!Array.isArray(previous))return;
      for(const old of previous) {
        if(typeof old!=='string') continue;
        const id=catalog.has('course:'+old)?'course:'+old:'call:'+old;
        saved.set(id,{title:catalog.get(id)?.title||old,stage:stages[0],checks:[]});
      }
      if(saved.size)persist('原有收藏已加入申请清单');
    }catch{ /* Ignore an unreadable legacy list without replacing it. */ }
  }
  function notice(label) {
    const box = $('#saveNotice');
    box.textContent = label;
    box.hidden = false;
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => { box.hidden = true; }, 2600);
  }
  function sync() {
    document.querySelectorAll('[data-saved-count]').forEach(n => {
      n.hidden = !saved.size;
      n.textContent = saved.size;
    });
    document.querySelectorAll('[data-bookmark]').forEach(b => {
      const id = b.dataset.bookmark;
      const active = saved.has(id);
      b.setAttribute('aria-pressed',String(active));
      b.setAttribute('aria-label',(active?'移出清单，':'加入清单，') + entryName(catalog.get(id)));
      b.title = active ? '移出清单' : '加入申请清单';
      if (b.lastElementChild?.tagName === 'SPAN') b.lastElementChild.textContent = active?'已收藏':'加入清单';
    });
    if (memory) $('#feedNote').hidden = false;
    if (memory) $('#feedNote').textContent = '本机存储不可用。进度将仅保留在本页，请及时导出清单。';
  }
  function persist(message) {
    try { if (!memory) localStorage.setItem(key,JSON.stringify([...saved])); }
    catch { memory = true; }
    sync();
    if (message) notice(message);
  }
  // Localise recruitment copy without altering the source, evidence or saved identifiers.
  const auditionText = text => typeof text === 'string' ? text.replace(/试唱/g,'试镜') : text;
  function safeLink(url) {
    try {
      const u = new URL(url);
      return ['https:','http:'].includes(u.protocol) && !u.username && !u.password ? u.href : '';
    } catch { return ''; }
  }
  // Editorial decisions have their own date. A regenerated feed is not a new verification.
  function validDate(value) {
    return /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value))
      && new Date(value).toISOString().slice(0,10) === value;
  }
  function exact(value) {
    return typeof value==='string' && validDate(value.slice(0,10)) &&
      /T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)$/.test(value)
      && Number.isFinite(Date.parse(value));
  }
  function trusted(r) {
    if(!r?.id || !r.title || r.publisher_status!=='official' || r.review_status!=='verified' || r.publication_status!=='published')return false;
    if(r.timezone){try{localDay(r);}catch{return false;}}
    if(r.disciplines&&(!Array.isArray(r.disciplines)||!r.disciplines.length))return false;
    if(r.tracks&&(!Array.isArray(r.tracks)||!r.tracks.length||r.tracks.some(t=>{
      if(!t?.role||!Array.isArray(t.disciplines)||!t.disciplines.length||!t.disciplines.every(k=>r.disciplines?.includes(k)))return true;
      const at=t.application_deadline_at, date=t.application_deadline_date, opens=t.application_open_at;
      return Boolean(at&&date||date&&!validDate(date)||at&&!exact(at)||opens&&!exact(opens)||
        opens&&at&&Date.parse(opens)>Date.parse(at)||opens&&date&&day(opens)>date||
        [t.source_url,t.application_url].some(url=>url&&!safeLink(url).startsWith('https://')));
    })))return false;
    const verified=r.last_verified_at||r.checked_at;
    if(!exact(verified)||Date.parse(verified)>Date.now()+60000)return false;
    if(!safeLink(r.source_url).startsWith('https://')||!Array.isArray(r.evidence))return false;
    const links=[r.source_url,r.announcement_url,r.official_pdf_url].filter(Boolean).map(safeLink);
    if(!r.evidence.some(e=>String(e?.excerpt||'').trim()&&exact(e.checked_at)&&Date.parse(e.checked_at)<=Date.now()+60000&&
      safeLink(e.url).startsWith('https://')&&links.includes(safeLink(e.url))))return false;
    const {application_deadline_at:at,application_deadline_date:date,application_open_at:opens}=r;
    if(at&&date||date&&!validDate(date)||at&&!exact(at)||opens&&!exact(opens))return false;
    if(opens&&(at&&Date.parse(opens)>Date.parse(at)||date&&day(opens)>date))return false;
    if([r.start_at,r.end_at,r.audition_start_at,r.audition_end_at,r.performance_start_at,r.performance_end_at].some(x=>x&&!exact(x)))return false;
    if(r.start_at&&r.end_at&&Date.parse(r.start_at)>Date.parse(r.end_at))return false;
    for(const key of ['audition_start','audition_end','performance_start','performance_end']){
      if(r[key+'_date']&&(!validDate(r[key+'_date'])||r[key+'_at']))return false;
    }
    if(r.audition_start_date>r.audition_end_date||r.performance_start_date>r.performance_end_date)return false;
    return true;
  }
  // A page number only identifies a passage together with the exact source PDF.
  function studyLink(item, page=1) {
    if (!/^[a-z0-9-]+$/.test(item.studyId||'') || !/^[a-f0-9]{64}$/.test(item.scoreSha256||'') ||
        !Number.isSafeInteger(item.scorePages) || !Number.isSafeInteger(page) || page<1 || page>item.scorePages) return '';
    return '#music-library/'+item.studyId+'/'+page+'/'+item.scoreSha256;
  }
  // Limit retries to these read-only assets. Bound the body read as well as the headers.
  async function readStudy(path, decode, current=()=>true) {
    for (let attempt=0; attempt<2; attempt++) {
      if (attempt) await new Promise(resolve=>setTimeout(resolve,350));
      if (!current()) throw Error('Reader closed or page changed');
      const ctl=new AbortController();
      const timer=setTimeout(()=>ctl.abort(),15000);
      try {
        const response=await fetch(path,{cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal:ctl.signal});
        if (!attempt && [502,503,504].includes(response.status) && !response.redirected && !response.headers.has('Retry-After')) continue;
        if (!response.ok || response.redirected) throw Error('HTTP '+response.status);
        return await decode(response);
      } catch (error) {
        if (attempt || !ctl.signal.aborted || error.name!=='AbortError') throw error;
      } finally { clearTimeout(timer); }
    }
  }
  async function get(file) {
    const url = new URL(file,location.href);
    if(url.origin !== location.origin || !url.pathname.includes('/data/')) throw Error('Invalid collection');
    const name = url.pathname.split('/').pop();
    async function decode(response) {
      const data = await response.json();
      if (!data.items || (name !== 'conservatori_zh.json' && !Array.isArray(data.items))) throw Error('Invalid collection');
      if(response.headers?.get('X-OperaLab-Cache')==='offline')data.offline=true;
      return data;
    }
    if (file==='data/repertoire.json') return readStudy(url,decode);
    async function readJSON(target) {
      const ctl = new AbortController();
      const timeout = setTimeout(() => ctl.abort(),15000);
      try {
        const response = await fetch(target,{cache:'no-store',signal:ctl.signal,credentials:'same-origin',referrerPolicy:'no-referrer'});
        if(!response.ok) throw Error('HTTP '+response.status);
        return await decode(response);
      } finally { clearTimeout(timeout); }
    }
    return readJSON(url);
  }
  const dateFormat = new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Rome',year:'numeric',month:'2-digit',day:'2-digit'});
  function day(raw = new Date()) {
    if (typeof raw === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
    return raw && Number.isFinite(+new Date(raw)) ? dateFormat.format(new Date(raw)) : '';
  }
  const subjects = {vocal:'声乐',opera_coaching:'艺术指导',collaborative_piano:'合作钢琴',piano:'钢琴'};
  const preference='operalab.discipline';
  let selectedSubject='';
  function readSubject(){
    try {
      const value=sessionStorage.getItem(preference);
      return Object.hasOwn(subjects,value)?value:'';
    } catch {return '';}
  }
  const subjectIds = item=>item.disciplines || ['vocal'];
  const subjectLabel = item=>subjectIds(item).map(id=>subjects[id]).filter(Boolean).join('、');
  function fits(item, id=selectedSubject){
    return !id || subjectIds(item).includes(id);
  }
  // A role query must match an applicant discipline, even if a different
  // programme mentions the instrument in its accompaniment or prerequisites.
  const subjectQueries = [
    ['opera_coaching', /声乐艺术指导|钢琴艺术指导|艺术指导|艺指|排练钢琴师?|\bopernkorrepetition\b|\b(?:maestr[oi] (?:collaborator[ei](?! pianistic)|preparator[ei]|sostitut[oi])|maestr[ae] (?:collaboratric[ei](?! pianistic)|preparatric[ei]|sostitut[ae])|repetiteurs?|(?:opera|vocal) coach(?:es|ing)?|korrepetition|korrepetitor(?:in|en|innen)?|solorepetitor(?:in|en|innen)?|(?:pianiste\s*[-–]\s*)?chef(?:fe|·fe)?s? de chant|rehearsal pianists?)\b/],
    ['collaborative_piano', /\bchant[- ]piano\b|\bliedgestaltung (?:fur )?klavier\b|钢琴伴奏|钢伴|钢琴合作|合作钢琴|\b(?:pianist[aei] (?:accompagnator[ei]|accompagnatric[ei]|collaborator[ei]|collaboratric[ei]|di accompagnamento)|(?:maestr[oi] )?collaborator[ei] pianistic[oi]|(?:maestr[ae] )?collaboratric[ei] pianistic(?:a|he)|accompagnamento pianistico|collaborative pian(?:o|ists?)|accompanists?|pianistes? accompagnat(?:eurs?|rices?)|accompagnement (?:au piano|pianistique)|liedbegleitung|liedbegleiter(?:in|innen)?|liedduos?|klavierbegleiter(?:in|innen)?|piano accompaniment|accompanying pianists?)\b/],
    ['piano', /钢琴独奏|钢琴演奏|钢琴|\b(?:pianoforte|cors[oi] pianistic[oi]|piano solo|solo piano|pianist[aei] solist[aei]|piano|pianists?|klavier(?:solo)?|klaviermeisterkurse?)\b/],
    ['vocal', /声乐|\b(?:gesang|gesangsmeisterkurs|operngesang|sanger(?:in|innen)?|chant(?: lyrique| baroque)?|chanteu(?:rs?|ses?)|canto(?: lirico)?|singers?|singing|voice|vocal)\b/]
  ];
  function subjectQuery(value) {
    const text=canon(value)
      .replace(/\b(?:klavier[ -]?kammermusik|piano chamber music|musique de chambre [–-]? ?(?:profil recherche )?pianiste)\b/g,'合作钢琴 室内乐')
      .replace(/\b(klavier|gesangs)wettbewerb\b/g,(_,kind)=>kind==='klavier'?'klavier 比赛':'gesang 比赛')
      .replace(/\bconcours(?: international)? (?:de |pour )?/g,'比赛 ')
      .replace(/\b(?:vorsingen|auditions? pour)\b/g,'试镜 ')
      .replace(/\b(?:meisterkurse?|meisterklassen?|master ?classes|master ?class|stage de|cours de maitre)(?: (?:fur|de|di|for|pour))?\b/g,' 大师班 ');
    for(const [id,pattern] of subjectQueries){
      if(pattern.test(text))return {id,text:text.replace(pattern,' ').replace(/\s+/g,' ').trim()};
    }
    return {id:'',text:text.trim()};
  }
  function selectSubject(id){
    if(id===selectedSubject)return;
    selectedSubject=id;
    try{sessionStorage.setItem(preference,id);}catch{}
    for(const button of document.querySelectorAll('[data-subject]')){
      button.setAttribute('aria-pressed',String(button.dataset.subject===id));
    }
    document.dispatchEvent(new Event('disciplinechange'));
  }
  function mountSubjects(){
    selectedSubject=readSubject();
    for(const host of document.querySelectorAll('[data-disciplines]')){
      host.classList.add('discipline-filter');
      host.setAttribute('role','group');
      host.setAttribute('aria-label','按专业筛选');
      for(const [id,title] of Object.entries({'':'全部',...subjects})){
        const button=document.createElement('button');
        button.type='button';
        button.dataset.subject=id;
        button.textContent=title;
        button.setAttribute('aria-pressed',String(id===selectedSubject));
        button.addEventListener('click',()=>selectSubject(id));
        host.append(button);
      }
    }
    window.addEventListener('pageshow',e=>{if(e.persisted)selectSubject(readSubject());});
  }
  function localDay(item,now=new Date()){
    if(!item.timezone || item.timezone==='Europe/Rome')return day(now);
    return new Intl.DateTimeFormat('sv-SE',{timeZone:item.timezone}).format(now);
  }
  // The shared calendar uses Rome. Where a call also has a different
  // local clock, display both dates from the same instant, including DST.
  function localCutoff(item,raw){
    if(!item?.timezone||!raw?.includes('T')||!exact(raw))return '';
    const when=new Date(raw);
    const clock=timeZone=>new Intl.DateTimeFormat('zh-CN',{timeZone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(when);
    const date=localDay(item,when), time=clock(item.timezone);
    if(date===day(raw)&&time===clock('Europe/Rome'))return '';
    const [y,m,d]=date.split('-');
    const zone=item.timezone==='Europe/London'?'英国时间':'当地时间';
    return zone+' '+(y===day(raw).slice(0,4)?'':y+'年')+Number(m)+'月'+Number(d)+'日 '+time;
  }
  function deadlineLabel(item,raw){
    const local=localCutoff(item,raw);
    return label(raw)+(local?'（意大利时间） · '+local:'');
  }
  function cutoffClock(item){
    if(!item.deadline?.includes('T'))return '';
    const local=localCutoff(item,item.deadline);
    return label(item.deadline).slice(-5)+(local?' 意大利时间 · '+local.replace(/ (\d\d:\d\d)$/,'\u00a0$1'):' 截止');
  }
  // Directions inherit common terms unless the organizer specifies an exception.
  function directions(item,id=''){
    return (item.tracks||[]).filter(t=>fits(t,id)).map(t=>{
      const deadline=t.application_deadline_at||t.application_deadline_date||item.application_deadline_at||item.application_deadline_date;
      const opens=t.application_open_at||item.application_open_at;
      const closed=deadline && (deadline.includes('T')?Date.parse(deadline)<Date.now():deadline<localDay(item));
      return {...t,deadline,opens,timezone:item.timezone,sharedDeadline:!t.application_deadline_at&&!t.application_deadline_date&&!t.application_open_at,state:closed?'已截止':item.confirmation_required||item.deadline_conflict?'待确认':Date.parse(opens)>Date.now()?'预告中':deadline?'开放报名':'时间待公布'};
    });
  }
  function directionText(t){
    return [t.role,!t.sharedDeadline&&t.state,!t.sharedDeadline&&t.deadline&&'截止 '+(t.deadline.includes('T')?deadlineLabel(t,t.deadline):t.deadline),t.fee_label_zh,t.age_label_zh,t.eligibility_summary,t.materials_zh,t.benefits_zh].filter(Boolean).join(' · ');
  }
  function application(item,id=selectedSubject){
    if(!item.tracks?.length)return item;
    const tracks=directions(item,id);
    if(!tracks.length)return item;
    const sorted=tracks.sort((a,b)=>(a.deadline||'9999').localeCompare(b.deadline||'9999'));
    const next=sorted.find(t=>t.state==='开放报名')||sorted.find(t=>t.state==='预告中')||sorted.at(-1);
    const date=next.deadline||'';
    return {...item,application_open_at:next.opens,application_deadline_at:date.includes('T')?date:null,
      application_deadline_date:date.includes('T')?null:date};
  }
  function funding(item,id=selectedSubject){
    if(!item||item.confirmation_required||item.deadline_conflict||item.registration_status==='preview')return '';
    const tracks=directions(item,id).filter(t=>t.state==='开放报名');
    if(/^(?:税前)?(?:日薪|月薪|年薪|时薪)/.test(item.benefits_zh||''))return '有薪岗位';
    if(['music_competition','vocal_competition'].includes(item.opportunity_type)){
      return item.benefits_zh||tracks.some(t=>t.benefits_zh)?'比赛设奖':'';
    }
    if(tracks.some(t=>/奖学金|半额资助/.test(t.benefits_zh||'')))return '可申请奖学金';
    if(item.instrument_or_voice&&(item.fee_eur>0||/[€$]\s*\d|\d[ ,\d]*美元/.test(item.fee_label_zh||'')))return '付费课程';
    return '';
  }
  function statusLabel(item){
    const value=item.application_deadline_at||item.application_deadline_date;
    if(item.deadline_conflict||!value)return '时间待核实';
    const remaining=item.application_deadline_at?Date.parse(value)-Date.now():Date.parse(value)-Date.parse(localDay(item));
    if(remaining<0)return '报名截止';
    if(item.confirmation_required)return '报名待确认';
    if(Date.parse(item.application_open_at)>Date.now())return '预告中';
    return remaining<=3*86400000?'即将截止':'开放报名';
  }
  const filterApi={localCutoff,deadlineLabel,subjectQuery,subjectIds,subjectLabel,fits,selectSubject,localDay,directions,directionText,application,statusLabel,directoryMatches,programStatus,funding};
  // The static publisher uses the same source, date and evidence checks as the browser.
  if (typeof document === 'undefined') return {...filterApi,trusted, day, courseDay, safeLink, auditionText, parseBackup, backupText, studyLink, readStudy};
  function showBoardUpdate(stamps) {
    const time=$('#boardUpdated');
    if(!time)return;
    // Only timestamp a complete, online edition. A crawler run is not a content update.
    const now=Date.now();
    if(!stamps.length || !stamps.every(value=>exact(value)&&Date.parse(value)<=now)){
      time.hidden=true;
      time.removeAttribute('datetime');
      time.textContent='';
      return;
    }
    const latest=new Date(Math.max(...stamps.map(Date.parse)));
    const {scoreDay, reviewed}=time.dataset;
    const hasScores=validDate(scoreDay) && scoreDay<=day(now) && scoreDay>day(latest);
    const reviewOnly=exact(reviewed) && Date.parse(reviewed)<=now &&
      day(reviewed)>(hasScores ? scoreDay : day(latest));
    const format=new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',dateStyle:'long',timeStyle:'short',hourCycle:'h23'});
    const stamp=reviewOnly ? new Date(reviewed) : latest;
    const dateOnly=hasScores && !reviewOnly;
    time.dateTime=dateOnly ? scoreDay : stamp.toISOString();
    const dateText=dateOnly ? label(scoreDay).replaceAll(' ','') : format.format(stamp);
    time.textContent=(reviewOnly?'最近检查 ':'更新于 ')+dateText+' · 意大利时间';
    time.hidden=false;
  }
  function upcoming(raw,item={}) {
    if(!raw) return false;
    if(/^\d{4}-\d{2}-\d{2}$/.test(raw)) return validDate(raw) && raw >= localDay(item);
    return exact(raw) && Date.parse(raw) >= Date.now();
  }
  function label(raw) {
    if(!raw || !day(raw)) return '报名截止日期暂未公布';
    const [y,m,d] = day(raw).split('-');
    const time = raw.includes('T') ? ' ' + new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(raw)) : '';
    return y+' 年 '+Number(m)+' 月 '+Number(d)+' 日'+time;
  }
  // Keep the advertised term separate from the application deadline. Don't
  // turn a publication estimate or a registration date into a class date.
  function dateRange(start,end) {
    const first=day(start||''), last=day(end||'');
    if(!validDate(first))return '';
    const [y,m,d]=first.split('-').map(Number);
    let text=y+'年'+m+'月'+d+'日';
    if(!validDate(last)||first>=last)return text;
    const [ey,em,ed]=last.split('-').map(Number);
    return text+'—'+(ey!==y?ey+'年':'')+(ey!==y||em!==m?em+'月':'')+ed+'日';
  }
  function courseDay(x,raw){
    if(!raw || !raw.includes('T') || !x.timezone || !Number.isFinite(Date.parse(raw)))return day(raw||'');
    return localDay(x,new Date(raw));
  }
  function courseDates(x) {
    if(x.date_label_zh?.startsWith('两期选一'))return x.date_label_zh;
    const dates=dateRange(courseDay(x,x.start_at),courseDay(x,x.end_at));
    if(dates)return dates;
    return String(x.date_label_zh||'').split(/[；;（(]/)[0].trim();
  }
  function sessionOf(r) {
    if(r.type==='master'){
      if(!r.courseDates||/学年$/.test(r.courseDates))return r.courseDates||'';
      return '课程日期 '+r.courseDates;
    }
    const dates=dateRange(r.event,r.eventEnd);
    if(dates)return (r.eventLabel||'活动日期')+' '+dates;
    const schoolYear=r.originalTitle?.match(/\banno accademico\s+(\d{4}[/–-]\d{2,4})/i);
    if(schoolYear)return schoolYear[1]+' 学年';
    const term=r.school&&r.eligibility?.match(/\d{4}\s*[–—-]\s*\d{4}\s*(?:学年|[一二三四五六]年制课程)/);
    return term?term[0]:'';
  }
  function entryName(r) {
    return r?[r.title,r.session].filter(Boolean).join(' · '):'项目';
  }
  function add(record) {
    if(record.record?.confirmation_required)record={...record,state:'unconfirmed'};
    const group=record.kind==='歌剧院培训'?'培训':categories[record.type]||record.kind;
    const session=sessionOf(record);
    const search=canon([funding(record.record||record.courseRecord),subjectLabel(record),...(record.tracks||[]).filter(t=>fits(t)).map(t=>[t.role,t.materials_zh].join(' ')),record.title,record.originalTitle,record.record?.role,record.teacher,record.place,record.placeAliases,translated(record.place),cityNames(record.place),record.summary,record.source,record.voices?.join(" "),record.kind,group,session,record.repertoire,['opera_role','choir'].includes(record.type)?'试镜 audition audizione casting':''].join(' '));
    catalog.set(record.id,{...record,group,session,search,url:safeLink(record.url)});
    return record.id;
  }
  function saveButton(id, compact=false) {
    if (!catalog.get(id)?.title) return '';
    const title = entryName(catalog.get(id));
    const active = saved.has(id);
    return '<button type="button" class="bookmark'+(compact?' compact':'')+'" data-bookmark="'+esc(id)+'" aria-label="'+esc((active?'移出清单，':'加入清单，')+title)+'" aria-pressed="'+active+'" title="'+(active?'移出清单':'加入申请清单')+'">'+marker+(compact?'':'<span>'+(active?'已收藏':'加入清单')+'</span>')+'</button>';
  }
  function course(x, state) {
    return add({courseRecord:x,warning:x.source_warning_zh,disciplines:subjectIds(x),tracks:x.tracks,id:'course:'+x.id, title:auditionText(x.title_zh||x.title), kind:'大师班',type:'master',originalTitle:x.title,teacher:x.teacher,verificationCheckedAt:x.last_verified_at||x.checked_at,feeLabel:x.fee_label_zh,summary:x.description_zh,source:x.source_name,url:x.source_url,
      courseDates:courseDates(x),timezone:x.timezone,placeAliases:coursePlace(x),repertoire:x.focus_zh?.includes('《')?x.focus_zh:'',
      path:'masterclasses.html?id='+encodeURIComponent(x.id)+'#masterList', place:x.location,
      deadline:x.application_deadline_at||x.application_deadline_date||'',state:x.confirmation_required&&state==='open'?'unconfirmed':state});
  }
  const order = (a,b) => (day(a?.deadline)||'9999').localeCompare(day(b?.deadline)||'9999') || String(a?.deadline||'').localeCompare(String(b?.deadline||''));
  const ready = record => record && !['closed','preview','unconfirmed'].includes(record.state) && upcoming(record.deadline,record);
  const stacked=window.matchMedia?.('(max-width: 849px)');
  stacked?.addEventListener('change',()=>{if(selected)diary();});
  let month = day().slice(0,7), selected = '', more = false, group = '';
  function resetBoard(){
    selected='';group='';more=false;$('#query').value='';diary();
  }
  function dayHeading(date) {
    const weekday='日一二三四五六'[new Date(date).getUTCDay()];
    return dateRange(date)+' 周'+weekday;
  }
  function renderDay(entries) {
    const details=$('#dayDetails');
    details.hidden=!selected||!stacked?.matches;
    if(details.hidden){details.replaceChildren();return;}
    details.innerHTML='<div class="day-heading"><h3>'+dayHeading(selected)+'</h3><span>报名截止</span></div>'+
      entries.map(e=>{
        const time=cutoffClock(e);
        const context=[time,e.session].filter(Boolean).join(' · ');
        return '<a href="'+esc(e.path)+'"><strong>'+esc(e.title)+'</strong>'+
          (context?'<span>'+esc(context)+'</span>':'')+
          (e.repertoire?'<small>'+esc(e.repertoire)+'</small>':'')+'</a>';
      }).join('');
  }
  function diary() {
    if (!$('#diary')) return;
    const rank = r=>ready(r)?0:r.state==='closed'||r.deadline&&!upcoming(r.deadline,r)?3:r.state==='preview'?2:1;
    const all=[...catalog.values()].filter(r=>fits(r)&&r.type&&rank(r)!==3).sort((a,b)=>rank(a)-rank(b)||order(a,b));
    const issue=$('#issueSummary');
    if(issue){
      const timed=all.filter(ready).length,preview=all.filter(r=>r.state==='preview').length;
      issue.dataset.automatic=[
        timed?timed+' 项正在报名':'',preview?preview+' 门大师班预告':''
      ].filter(Boolean).join('，')||'近期试镜、比赛和大师班';
      issue.textContent=issue.dataset.caption||issue.dataset.automatic;

    }
    const query=canon(auditionText($('#query').value));
    const groups=['',...new Set(all.map(r=>r.group))];
    if(!groups.includes(group))group='';
    const tabs=$('#agendaTabs');
    if(tabs.children.length!==groups.length||groups.some((g,i)=>tabs.children[i]?.dataset.group!==g)){
      tabs.innerHTML=groups.map(g=>'<button type="button" data-group="'+esc(g)+'">'+esc(g||'全部')+'</button>').join('');
    }
    for(const button of tabs.children)button.setAttribute('aria-pressed',String(group===button.dataset.group));
    const subject=subjectQuery(query);
    const terms=termsFor(subject.text);
    const matches=all.filter(e=>fits(e,subject.id)&&(!group||group===e.group)&&matchesTerms(e,terms));
    const flags=matches.filter(r=>r.warning||r.deadlineConflict);
    $('#errata').hidden=!flags.length;
    $('#correctionList').innerHTML=flags.map(r=>'<a href="'+esc(r.path)+'">'+esc(r.title)+' ↗</a><p>'+esc(r.warning||r.notes||'截止日期有出入，请向主办方确认。')+'</p>').join('');
    const schools=showDirectory(terms,subject.id);
    const entries = matches.filter(ready);
    const summary=$('#filterSummary');
    if(selected&&!entries.some(e=>day(e.deadline)===selected))selected='';
    // The full list sits above the calendar on phones. Leave it in place
    // and show the selected day by the grid, so changing days doesn't move it.
    const dailyEntries=selected?entries.filter(e=>day(e.deadline)===selected):[];
    const filterDay=selected&&!stacked?.matches;
    summary.hidden=!query&&!group&&!filterDay;
    const shown=filterDay?dailyEntries:matches;
    summary.textContent=[filterDay?dayHeading(selected):'',query?'“'+$('#query').value.trim()+'”':'',group,shown.length+' 项机会',schools?schools+' 条院校资料':''].filter(Boolean).join(' · ');
    renderDay(dailyEntries);
    const toggle = $('#showMore');
    if(schools&&shown.length){
      const jump=document.createElement('button');
      jump.type='button';jump.className='plain';jump.textContent='看院校 ↓';
      jump.onclick=()=>{
        const section=$('#directoryHits');
        section.tabIndex=-1;section.focus({preventScroll:true});section.scrollIntoView({block:'start'});
      };
      summary.append(' ',jump);
    }
    toggle.hidden = !filterDay && matches.length <= 5 && !query && !group;
    toggle.textContent = filterDay ? '返回列表' : query||group?'清除筛选':more ? '收起' : '查看全部';
    $('#nextTitle').textContent = filterDay ? '当日截止' : query?'搜索结果':group||more?'近期报名':'近期截止';
    const row=e=>{
      const [year,m,d] = day(e.deadline).split('-');
      const place = (e.place||'').replace(/\s*[,·]?\s*(Italia|Italy)$/i,'').trim().replace(/^Online$/i,'线上');
      const when = ready(e) ? '<time datetime="'+esc(e.deadline)+'" aria-label="截止于'+esc(deadlineLabel(e,e.deadline))+'"><b>'+d+'</b><span>'+Number(m)+' 月</span><small>'+year+'</small></time>' :
        '<span class="agenda-state">'+(e.deadlineConflict?'注意':e.state==='unconfirmed'?'待确认':e.state==='preview'?'预告':'未定')+'</span>';
      const city=Object.entries(cities).sort(([a],[b])=>place.indexOf(a)-place.indexOf(b)).find(([name])=>!['Italia','Italy'].includes(name)&&place.includes(name));
      const where=city?city[1]+' '+city[0]:place;
      const clock=ready(e)?cutoffClock(e):'';
      const courseFee=(e.feeLabel||'').replace(/^(正式学员|报名费|学费)[：\s]*/,'$1 ').split(/[（；]/)[0];
      const fee=e.type==='master'?(/尚未公布|待公布/.test(courseFee)?'':courseFee):(e.feeLabel||(e.feeEur==null?'':e.feeEur===0?'免报名费':'€'+e.feeEur));
      const metadata=[where,clock,funding(e.record||e.courseRecord,subject.id||selectedSubject),fee,e.state==='unconfirmed'&&'原公告截止 '+label(e.deadline)].filter(Boolean).map(t=>'<span>'+esc(t)+'</span>').join('');

      return '<div class="agenda-row"><a href="'+esc(e.path)+'">'+when+
        '<div class="agenda-copy"><div class="byline"><span>'+esc(e.group)+'</span>'+(e.session?'<span>'+esc(e.session)+'</span>':'')+'</div>'+
        '<h3>'+esc(e.title)+'</h3>'+(e.repertoire?'<p class="row-works">'+esc(e.repertoire)+'</p>':'')+
        '<div class="row-facts">'+metadata+(e.deadlineConflict?'<strong>简章中的截止日期不一致</strong>':e.warning?'<strong>请看简章说明</strong>':'')+'</div></div></a>'+saveButton(e.id,true)+'</div>';
    };
    $('#nextList').innerHTML = shown.length ? shown.slice(0,filterDay||more||query||group ? undefined : 5).map(row).join(''):
      schools?'':'<p class="quiet">没有找到符合条件的项目。<button class="plain" id="clearBoard" type="button">清除筛选</button> <button class="plain" type="button" data-feedback="信息遗漏">补充遗漏信息</button></p>';
    $('#agendaNote').hidden=!shown.length;
    $('#clearBoard')?.addEventListener('click',resetBoard);
    const [year,num] = month.split('-').map(Number);
    const other=filterDay?entries.filter(e=>day(e.deadline).startsWith(month)&&day(e.deadline)!==selected):[];
    $('#otherDays').hidden=!other.length;
    $('#otherDays').innerHTML=other.length?'<h3>'+num+' 月其他截止日</h3>'+other.map(row).join(''):'';
    const days = new Date(Date.UTC(year,num,0)).getUTCDate();
    const start = (new Date(Date.UTC(year,num-1,1)).getUTCDay()+6)%7;
    $('#calendarMonth').textContent = year+' 年 '+num+' 月';
    let html = [...'一二三四五六日'].map(w=>'<span class="weekday">'+w+'</span>').join('') + '<span></span>'.repeat(start);
    for(let i=1;i<=days;i++) {
      const date = month+'-'+String(i).padStart(2,'0');
      const daily = entries.filter(e=>day(e.deadline)===date);
      const count = daily.length;
      const attr = date===day()?' aria-current="date"':'';
      html += count ? '<button type="button" data-day="'+date+'" aria-controls="'+(stacked?.matches?'dayDetails':'nextList')+'" aria-pressed="'+(date===selected)+'" aria-label="'+dayHeading(date)+'，'+count+' 个项目截止" title="'+esc(daily.map(entryName).join('\n'))+'"'+attr+'>'+i+'</button>' : '<span'+attr+'>'+i+'</span>';
    }
    $('#dates').innerHTML = html;
    const status=$('#monthStatus');
    status.hidden=entries.some(e=>day(e.deadline).startsWith(month));
    const next=entries.find(e=>day(e.deadline).slice(0,7)>month);
    status.textContent=status.hidden?'':query||group?'本月没有符合条件的截止日。':'这个月没有报名截止日。';
    if(!status.hidden&&next){
      const [y,m]=day(next.deadline).split('-');
      status.insertAdjacentHTML('beforeend','<button type="button" class="plain" data-next-month="'+y+'-'+m+'">查看 '+y+'年'+Number(m)+'月</button>');
    }
    $('#thisMonth').disabled=month===day().slice(0,7)&&!selected;
    return matches.length+schools;
  }
  function changeMonth(delta) {
    const [year,m] = month.split('-').map(Number);
    month = delta ? new Date(Date.UTC(year,m-1+delta,1)).toISOString().slice(0,7) : day().slice(0,7);
    selected = ''; diary();
  }
  $('#monthStatus')?.addEventListener('click',e=>{
    if(!e.target.dataset.nextMonth)return;
    month=e.target.dataset.nextMonth;selected='';diary();
    $('#calendarTitle').focus();
  });
  $('#boardSearch')?.addEventListener('submit',e=>{
    e.preventDefault();selected='';more=true;
    const hits=diary(), {ready,directory}=e.currentTarget.dataset;
    if(ready&&directory&&$('#query').value.trim()){
      document.dispatchEvent(new Event(hits?'operalab-search-hit':'operalab-search-empty'));
    }
    $('#nextTitle').focus({preventScroll:true});
    $('#board').scrollIntoView({block:'start'});
  });
  $('#jumpCalendar')?.addEventListener('click',()=>{
    $('#calendarTitle').focus({preventScroll:true});
    $('#calendar').scrollIntoView({block:'start'});
  });
  $('#prevMonth')?.addEventListener('click',()=>changeMonth(-1));
  $('#nextMonth')?.addEventListener('click',()=>changeMonth(1));
  $('#thisMonth')?.addEventListener('click',()=>changeMonth(0));
  $('#showMore')?.addEventListener('click',()=>{
    if(!selected||stacked?.matches){
      if(group||$('#query').value){resetBoard();return;}
      more=!more;
    }
    selected='';diary();
  });
  $('#query')?.addEventListener('input',()=>{selected='';more=false;diary();});
  $('#agendaTabs')?.addEventListener('click',e=>{
    if(!e.target.matches('[data-group]'))return;
    group=e.target.dataset.group;selected='';more=false;diary();
  });
  $('#dates')?.addEventListener('click',e=>{
    const value = e.target.dataset.day;
    if(!value) return;
    selected = selected===value?'':value; diary();
    $('#dates [data-day="'+value+'"]')?.focus({preventScroll:true});
    if(stacked?.matches)$('#calendar').scrollIntoView({block:'start',behavior:'instant'});
    else if(selected)$('#diary').scrollIntoView({block:'start',behavior:'instant'});
  });
  function statusOf(record) {
    if(!record) return '当前列表里没有这个项目，请查看主办方公告';
    if(record.state==='closed'||(record.deadline&&!upcoming(record.deadline,record))) return '报名已截止';
    if(record.deadlineConflict)return '截止日期有出入，请向主办方确认';
    if(record.state==='unconfirmed')return '报名待确认 · 请查看主办方公告';
    if(record.state==='preview') return '课程预告';
    return record.deadline ? '报名截止 '+deadlineLabel(record,record.deadline) : '报名时间见简章';
  }
  function renderPlans() {
    const root = $('#planList');
    if(!root) return;
    const filter = $('#planFilter').value;
    $('#exportPlan').disabled = !saved.size;
    if ($('#backupPlan')) $('#backupPlan').disabled = !saved.size;
    const items = [...saved].filter(([,v])=>!filter||filter===v.stage).sort(([a],[b])=>order(catalog.get(a),catalog.get(b)));
    root.innerHTML = items.map(([id,item])=>{
      const r = catalog.get(id);
      const title = r?.title || item.title;
      return '<article class="application" data-entry="'+esc(id)+'"><div><p class="quiet">'+esc(statusOf(r))+'</p><h3>'+(r?'<a href="'+esc(r.path)+'">'+esc(title)+'</a>':esc(title))+'</h3>'+
      (r?.session?'<p class="plan-session">'+esc(r.session)+'</p>':'')+
      '<div class="app-actions">'+(r?.url?'<a href="'+esc(r.url)+'" target="_blank" rel="noopener noreferrer">主办方公告</a>':'')+(ready(r)?window.calendarLink(title,r.deadline,r.url,'',r.session): '')+
      '<button class="plain" type="button" data-remove>移除</button></div></div>'+
      '<div><label class="progress-label">进度<select data-stage aria-label="'+esc(title)+'的申请进度">'+stages.map(s=>'<option'+(item.stage===s?' selected':'')+'>'+s+'</option>').join('')+'</select></label>'+
      '<fieldset><legend>准备事项 · <span>'+tasks.filter((_,i)=>item.checks.includes(i)).length+'</span> / '+tasks.length+'</legend>'+
      tasks.map((t,i)=>'<label><input type="checkbox" data-task="'+i+'"'+(item.checks.includes(i)?' checked':'')+'>'+t+'</label>').join('')+'</fieldset></div></article>';
    }).join('') || '<div class="empty">'+(saved.size?'这个阶段还没有项目。':'还没有收藏。选择项目旁的书签，即可开始准备申请。')+' <a data-open="open-calls" href="#open-calls">浏览招募与比赛</a></div>';
  }
  $('#planFilter')?.addEventListener('change',renderPlans);
  $('#planList')?.addEventListener('change',e=>{
    const card = e.target.closest('[data-entry]');
    const item = saved.get(card?.dataset.entry);
    if(!item) return;
    if(e.target.matches('[data-stage]')) {
      item.stage=e.target.value;
      if($('#planFilter').value) renderPlans();
    } else if(e.target.matches('[data-task]')) {
      item.checks = [...card.querySelectorAll('[data-task]:checked')].map(n=>Number(n.dataset.task));
      card.querySelector('legend span').textContent = item.checks.length;
    }
    persist();
  });
  const backupLimit = 2 * 1024 * 1024;
  function downloadPlan(blob, suffix) {
    const link=document.createElement('a');
    link.download='OperaLab-'+day()+suffix;
    link.href=URL.createObjectURL(blob);
    link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  }
  function feedback(message) {
    $('#planFeedback').textContent=message;
  }
  $('#backupPlan')?.addEventListener('click',()=>{
    try {
      const file=new Blob([backupText(saved)],{type:'application/json'});
      if(file.size>backupLimit) throw Error('size');
      downloadPlan(file,'-清单备份.json');
      feedback('请保存好这份 JSON 文件，换网址或设备时可用它恢复清单。');
    } catch { feedback('暂时无法备份，请先导出文字版保存。'); }
  });
  $('#restorePlan')?.addEventListener('click',()=>$('#planFile').click());
  $('#planFile')?.addEventListener('change',async e=>{
    const file=e.target.files[0];
    e.target.value='';
    if(!file) return;
    let incoming;
    try {
      if(file.size>backupLimit) throw Error('size');
      incoming=parseBackup(await file.text());
    } catch { return feedback('无法读取。请选择由“备份清单”保存的 JSON 文件，最大 2 MB。原清单未变。'); }
    let merged, kept=0;
    try {
      if(memory) throw Error('storage');
      // Reread after file selection so edits in another tab take precedence.
      merged=planEntries(JSON.parse(localStorage.getItem(key) ?? '[]'));
      for(const [id,item] of incoming) {
        if(merged.has(id)) kept++;
        else merged.set(id,item);
      }
      const text=JSON.stringify([...merged]);
      if(merged.size>2000 || new Blob([text]).size+100>backupLimit) {
        return feedback('合并后的清单太大。原清单未变，请保留备份文件。');
      }
      if(incoming.size>kept) localStorage.setItem(key,text);
    } catch { return feedback('无法保存到本机，原清单未变。请检查浏览器存储设置和剩余空间。'); }
    saved=merged;
    $('#planFilter').value='';
    sync();
    renderPlans();
    feedback('新增 '+(incoming.size-kept)+' 项。'+(kept?'已有的 '+kept+' 项保留了本机进度。':''));
  });
  $('#exportPlan')?.addEventListener('click',()=>{
    const report = [...saved].map(([id,item])=>{
      const r = catalog.get(id);
      return [r?entryName(r):item.title,item.stage+' · '+statusOf(r),r?.url||'',...tasks.map((t,i)=>(item.checks.includes(i)?'[x] ':'[ ] ')+t)].join('\n');
    }).join('\n\n');
    downloadPlan(new Blob(['OperaLab. 申请清单 · 意大利时间\n\n'+report],{type:'text/plain;charset=utf-8'}),'.txt');
  });
  const menu=$('.menu-switch');
  function setMenu(on) {
    menu.setAttribute('aria-expanded',String(on));
    menu.setAttribute('aria-label',on?'收起导航':'展开导航');
    $('#primaryNav').classList.toggle('visible',on);
  }
  document.addEventListener('click',e=>{
    if(menu) setMenu(!!e.target.closest('.menu-switch') && menu.getAttribute('aria-expanded')!=='true');
    const button=e.target.closest('[data-bookmark],[data-remove]');
    if(!button) return;
    const id=button.dataset.bookmark || button.closest('[data-entry]').dataset.entry;
    if(saved.has(id)) {
      const item=saved.get(id);
      if((item.checks.length||item.stage!==stages[0])&&!confirm('移除这个项目会清除已保存的申请进度。确定移除吗？')) return;
      saved.delete(id);persist('已移出申请清单');
    } else if(catalog.has(id)) {
      saved.set(id,{title:entryName(catalog.get(id)),stage:stages[0],checks:[]});persist('已加入申请清单');
      if(!memory)document.dispatchEvent(new Event('operalab-saved'));
    }
    renderPlans();
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&menu?.getAttribute('aria-expanded')==='true'){setMenu(false);menu.focus();}
  });
  window.addEventListener('storage',e=>{if(!memory&&(e.key===key||!e.key)){saved=read();sync();renderPlans();}});
  window.addEventListener('pageshow',()=>{if(!memory)saved=read();sync();renderPlans();});
  sync();
  mountSubjects();
  return {...filterApi,setDirectory,termsFor,cityNames,canon,trusted,validDate,auditionText,add,course,courseDates,courseDay,coursePlace,saveButton,day,upcoming,label,showBoardUpdate,diary,renderPlans,safeLink,get,catalog,importBookmarks,translated,studyLink,readStudy};
})();
