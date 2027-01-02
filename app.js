const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const sourceRoot = new URL('.', location.href);

/* Styles for the extra "this word also appears in the lyrics" group. */
(function searchExtraStyles(){
  if(document.getElementById('search-extra-styles'))return;
  const style=document.createElement('style');
  style.id='search-extra-styles';
  style.textContent='.music-extra{margin-top:18px;border:1px dashed var(--line);border-radius:12px;padding:0 16px;background:var(--paper-2)}'
    +'.music-extra summary{cursor:pointer;padding:13px 0;font-size:12px;color:var(--ink-soft);list-style:none}'
    +'.music-extra summary::-webkit-details-marker{display:none}'
    +'.music-extra[open] summary{border-bottom:1px solid var(--line)}'
    +'.music-extra-body{padding:12px 0 14px;display:flex;flex-direction:column;gap:14px}'
    +'.music-extra-row{display:flex;flex-direction:column;gap:3px}'
    +'.music-extra-row strong{font-family:var(--serif);font-size:15px;font-weight:600}'
    +'.music-match-line{font-size:12px;color:var(--ink-soft);line-height:1.6}'
    +'.music-extra-row .search-chip{align-self:flex-start;margin-top:2px}';
  document.head.appendChild(style);
})();

let repertoire = [];
let repertoireLoaded = false;
let archiveLoaded = false;
let archiveLoading = false;
let archiveFailed = false;
let archiveCount = 0;
let musicCategory = 'all';
let openedPianoLibrary = false;
let libraryScores = [];
let libraryLoaded = false;
let libraryLoading = false;
let libraryFailed = false;
let repertoireCandidates = [];
let candidatesLoaded = false;
let candidatesLoading = false;
let candidatesFailed = false;
let masterclassCount = null;
let callsReady=false, coursesReady=false, callsFailed=false, schoolsFailed=false;
let europeInstitutions = [];
let internationalPrograms = [];
let europeQuery = "";
let europeCountry = "all";
let conservatoriData = [];
let manualNotes = {};
let zhNotes = {};
let consQuery = '';
let consDateOnly = false;
let consLevelFilter = 'all';
let consAudienceFilter = 'all';
let academyQuery = '';
let academyDateOnly = false;
let installPrompt = null;

let opportunities = [];

function esc(text=''){return String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
/* Public-facing excerpts retain their source record unchanged while omitting precise street numbers and postcodes. */
function publicExcerpt(value){
  return String(value||'')
    .replace(/\b(Via|Viale|Piazza|Piazzale|Corso|Largo|Strada|Vicolo|Rue|Street|Avenue)\s+([^,;|]+?)\s+\d+[A-Za-z]?(?=[,;|]|$)/gi,'$1 $2')
    .replace(/\b\d{5}\b/g,'')
    .replace(/\s{2,}/g,' ')
    .replace(/[\s,;:·–—-]+$/g,'')
    .trim();
}
/* 抓下来的记录里，work 位置偶尔存的是目录路径、poet 位置存的是译者署名，都不是我们能展示的东西。 */
function cleanName(value){
  const text=String(value||'')
    .replace(/(?:https?:\/\/)?\S*\/lieder\/\S*|\S*\.html\?\S*/gi,' ')
    .replace(/\s{2,}/g,' ')
    .replace(/^[·,;:\-]+|[·,;:\-]+$/g,'')
    .trim();
  if(!text)return '';
  if(/^\/|^http|\?/.test(text))return '';
  return text;
}
function poetOf(item){
  const poet=cleanName(item.poet);
  if(!poet)return '';
  if(/translation|translated|possibly|unknown|anonymous|attributed/gi.test(poet))return '';
  if(/^from /i.test(poet))return '';
  if(poet.length>26)return '';
  return poet;
}
function bylineOf(item){
  const work=cleanName(item.work);
  const poet=poetOf(item);
  return [cleanName(item.composer),work||(poet?'词：'+poet:'')].filter(Boolean).join(' · ');
}
/* 文本来源偶尔存的是乐谱站地址，那就不要说成“原文来自” */
function sourceNoteOf(item){
  const name=cleanName(item.textSourceName||'').replace(/原文$/,'').trim();
  if(/IMSLP|imslp/i.test(name))return '作品资料来自 IMSLP。';
  return `文本来源：${name||'公开文本来源'}。`;
}
const languageNames={it:"意大利语",fr:"法语",en:"英语",de:"德语",es:"西班牙语",pt:"葡萄牙语",ru:"俄语",da:"丹麦语",sv:"瑞典语",no:"挪威语",nl:"荷兰语",pl:"波兰语",cs:"捷克语",hu:"匈牙利语",fi:"芬兰语",el:"希腊语",la:"拉丁语",is:"冰岛语",cy:"威尔士语",ga:"爱尔兰语",sco:"苏格兰语",gd:"苏格兰盖尔语",ca:"加泰罗尼亚语",ro:"罗马尼亚语",hr:"克罗地亚语",sr:"塞尔维亚语",bg:"保加利亚语",uk:"乌克兰语",sl:"斯洛文尼亚语",sk:"斯洛伐克语",et:"爱沙尼亚语",lv:"拉脱维亚语",lt:"立陶宛语",ka:"格鲁吉亚语",hy:"亚美尼亚语",eo:"世界语",he:"希伯来语",yi:"意第绪语",ar:"阿拉伯语",tr:"土耳其语",fa:"波斯语",hi:"印地语",ja:"日语",ko:"韩语",zh:"中文",id:"印尼语",ms:"马来语",tl:"他加禄语",vi:"越南语",th:"泰语",scn:"西西里语",nap:"那不勒斯语",vec:"威尼斯语",lmo:"伦巴第语",oc:"奥克语",eu:"巴斯克语",gl:"加利西亚语",rm:"罗曼什语",af:"南非荷兰语",und:"原文语言"};
function languageLabel(code="it"){const key=String(code).toLowerCase().split("-")[0];return languageNames[key]||"原文语言";}
function googleReadUrl(item){
  if((item.text||"").length>5000)return "";
  const language=String(item.language||"auto").toLowerCase().split("-")[0];
  const url=new URL("https://translate.google.com/");
  url.searchParams.set("sl",language);
  url.searchParams.set("tl","zh-CN");
  url.searchParams.set("hl","zh-CN");
  url.searchParams.set("text",item.text||"");
  url.searchParams.set("op","translate");
  return url.toString();
}
function normalizeSearch(value=""){
  return String(value).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLocaleLowerCase().replace(/[’']/g,"").replace(/[^a-z0-9\u3400-\u9fff]+/g," ").trim().replace(/\s+/g," ");
}
function editDistance(a,b,limit){
  const left=Array.from(a),right=Array.from(b);
  if(Math.abs(left.length-right.length)>limit)return limit+1;
  let previous=right.map((_,i)=>i+1);
  previous.unshift(0);
  for(let i=0;i<left.length;i++){
    const current=[i+1];
    let rowMin=current[0];
    for(let j=0;j<right.length;j++){
      current[j+1]=Math.min(current[j]+1,previous[j+1]+1,previous[j]+(left[i]===right[j]?0:1));
      rowMin=Math.min(rowMin,current[j+1]);
    }
    if(rowMin>limit)return limit+1;
    previous=current;
  }
  return previous[right.length];
}
function closeSearchWord(queryWord,candidateWord){
  if(queryWord===candidateWord)return true;
  if(queryWord.length<=3||candidateWord.length<=3)return false;
  const limit=queryWord.length<=6?1:2;
  return editDistance(queryWord,candidateWord,limit)<=limit;
}
function fuzzyFieldMatch(query,field){
  if(!query||!field)return false;
  if(field.includes(query))return true;
  const queryWords=query.split(" ");
  const fieldWords=field.split(" ");
  if(queryWords.some(word=>/[\u3400-\u9fff]/.test(word)))return false;
  return queryWords.every(word=>fieldWords.some(candidate=>closeSearchWord(word,candidate)));
}

/* ---------- dates ---------- */
const MONTHS={gennaio:1,febbraio:2,marzo:3,aprile:4,maggio:5,giugno:6,luglio:7,agosto:8,settembre:9,ottobre:10,novembre:11,dicembre:12};
function isoFromText(text){
  const source=String(text||'');
  const slash=[...source.matchAll(/(\d{1,2})\/(\d{1,2})\/(20\d{2})/g)];
  if(slash.length){const m=slash[slash.length-1];return `${m[3]}-${String(m[2]).padStart(2,'0')}-${String(m[1]).padStart(2,'0')}`;}
  const named=[...source.matchAll(/(\d{1,2})\s*(?:º|°)?\s*(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s*(20\d{2})/gi)];
  if(named.length){const m=named[named.length-1];return `${m[3]}-${String(MONTHS[m[2].toLowerCase()]).padStart(2,'0')}-${String(m[1]).padStart(2,'0')}`;}
  const iso=[...source.matchAll(/\b(20\d{2})-(\d{2})-(\d{2})\b/g)];
  if(iso.length){const m=iso[iso.length-1];return `${m[1]}-${m[2]}-${m[3]}`;}
  return '';
}
function zhIsoFromText(text){
  const hits=[...String(text||'').matchAll(/(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})/g)];
  if(!hits.length)return '';
  const m=hits[hits.length-1];
  return `${m[1]}-${String(m[2]).padStart(2,'0')}-${String(m[3]).padStart(2,'0')}`;
}
function zhDate(iso){
  if(!iso)return '';
  const [y,m,d]=iso.split('-');
  return `${y} 年 ${Number(m)} 月 ${Number(d)} 日`;
}
function daysUntil(iso){
  if(!iso)return null;
  const today=romeTodayDate();
  const [ty,tm,td]=today.split('-').map(Number);
  const [dy,dm,dd]=iso.split('-').map(Number);
  if(!ty||!dy)return null;
  const diff=Math.round((Date.UTC(dy,dm-1,dd)-Date.UTC(ty,tm-1,td))/86400000);
  return Number.isFinite(diff)?diff:null;
}
function currentRomeYear(){return Number(new Intl.DateTimeFormat('en',{timeZone:'Europe/Rome',year:'numeric'}).format(new Date()));}
function currentOrFutureAcademicDate(value){
  const match=String(value||'').match(/^(20\d{2})-\d{2}-\d{2}$/);
  return match&&Number(match[1])>=currentRomeYear()?value:'';
}
function countdown(iso){
  const left=daysUntil(iso);
  if(left===null)return '';
  if(left<0)return ' · 已截止';
  if(left===0)return ' · 今天截止';
  return ` · 剩\u00a0${left}\u00a0天`;
}
function formatDate(iso){return new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',month:'long',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(new Date(iso));}
function formatVerificationDate(iso){return new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(iso));}
function romeTodayDate(){
  const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Rome',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
  const values=Object.fromEntries(parts.filter(part=>part.type!=='literal').map(part=>[part.type,part.value]));
  return values.year+'-'+values.month+'-'+values.day;
}
function formatDateOnly(value){
  const [year,month,day]=String(value).split('-').map(Number);
  return new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',month:'long',day:'numeric'}).format(new Date(Date.UTC(year,month-1,day,12)));
}

/* 把英文日期、冗余前缀改成人话再上屏 */
function humanText(value){
  let text=String(Opera.auditionText(value)||'').trim();
  text=text.replace(/^(报名申请|报名截止日期|报名截止|报名时间|注册申请截止日期|注册报名截止日期|入学考试|声乐入学考试|考试日期|考试时间|报名|考试|要求)：/,'');
  text=text.replace(/(20\d{2})-(\d{2})-(\d{2})/g,(m,y,mo,d)=>`${y} 年 ${Number(mo)} 月 ${Number(d)} 日`);
  text=text.replace(/（已截止）/g,'，已过');
  return text;
}

/* ---------- repertoire search ---------- */
function itemNorm(item){
  if(!item.__norm){
    item.__norm={
      title:normalizeSearch(item.title||''),
      aliases:(item.aliases||[]).map(normalizeSearch),
      work:normalizeSearch(cleanName(item.work||'')),
      composer:normalizeSearch(cleanName(item.composer||'')),
      poet:normalizeSearch(poetOf(item)),
      text:normalizeSearch(item.text||'')
    };
  }
  return item.__norm;
}
function hasWord(field,term){
  if(!field||!term)return false;
  if(/[\u3400-\u9fff]/.test(term))return field.includes(term);
  const words=field.split(' ');
  if(words.includes(term))return true;
  if(term.length>=5&&words.some(word=>word.startsWith(term)))return true;
  return false;
}
function scoreName(item,term){
  if(!term)return 0;
  const n=itemNorm(item);
  if(n.title===term)return 100;
  if(n.aliases.some(alias=>alias===term))return 94;
  if(n.title.startsWith(term))return 88;
  if(n.aliases.some(alias=>alias&&alias.startsWith(term)))return 80;
  if(term.length>=3&&n.title.split(' ').some(word=>word.startsWith(term)))return 74;
  if(term.length>=4&&n.title.includes(term))return 68;
  if(n.work&&hasWord(n.work,term))return 60;
  if(n.aliases.some(alias=>alias&&alias.includes(term)))return 54;
  if(n.composer&&hasWord(n.composer,term))return 44;
  if(n.poet&&hasWord(n.poet,term))return 34;
  if(fuzzyFieldMatch(term,n.title)||n.aliases.some(alias=>fuzzyFieldMatch(term,alias)))return 12;
  return 0;
}
function textHit(item,term){
  const normalized=itemNorm(item).text;
  if(!normalized||!term)return null;
  const words=normalized.split(' ');
  let count=0;
  if(words.includes(term))count=words.filter(word=>word===term).length;
  else if(term.length>=5)count=words.filter(word=>word.startsWith(term)).length;
  if(!count)return null;
  const lines=(item.text||'').replace(/\t/g,' ').split('\n');
  let line='';
  for(const raw of lines){
    const nl=normalizeSearch(raw);
    if(!nl)continue;
    const lw=nl.split(' ');
    if(lw.includes(term)||(term.length>=5&&lw.some(word=>word.startsWith(term)))){line=raw.trim().slice(0,96);break;}
  }
  return {count,line:line||(item.text||'').replace(/\s+/g,' ').slice(0,96)};
}
function matchItem(item,terms){
  let nameScore=101, hitTerm='', firstText=null, matched=true;
  for(const term of terms){
    const ns=scoreName(item,term);
    const th=textHit(item,term);
    if(!ns&&!th){matched=false;break;}
    if(ns){if(ns<nameScore){nameScore=ns;hitTerm=term;}}
    else nameScore=0;
    if(th&&!firstText)firstText=th;
  }
  if(!matched)return null;
  return {item,nameScore:nameScore>=101?0:nameScore,term:hitTerm||terms[0],text:firstText};
}
/* 占位式的“大意”字串不展示；只有真正写过中文大意的才出这一段 */
function summaryOf(item){
  const text=String(item.summary||'').trim();
  if(!text)return '';
  if(/尚未人工翻译|LiederNet 收录的声乐文本/.test(text))return '';
  return text;
}
const voicePatterns={tenor:/男高音|tenor/i,soprano:/女高音|soprano/i,mezzo:/女中音|mezzo/i,baritone:/男中音|baritone/i,bass:/男低音|basso|bass/i,contralto:/女低音|contralto/i};
function matchesVoiceFilter(item,filter){return filter==='all'||Boolean((voicePatterns[filter]||/$a/).test(String(item.voice||'')));}
function musicIntent(raw,filter){
  const voiceNames={男高音:"tenor",女高音:"soprano",女中音:"mezzo",男中音:"baritone",男低音:"bass",女低音:"contralto"};
  const composers={普契尼:"Puccini",莫扎特:"Mozart",威尔第:"Verdi",舒伯特:"Schubert",罗西尼:"Rossini",多尼采蒂:"Donizetti",贝利尼:"Bellini"};
  const voices=Object.keys(voiceNames).filter(v=>raw.includes(v));
  const names=Object.keys(composers).filter(n=>raw.includes(n));
  if(names.length!==1||voices.length>1||/假声|不要|除了|不含/.test(raw))return null;
  const name=names[0],voice=voices[0];
  const rest=raw.replace(name,"").replace(voice||"","").replace(/帮我|推荐|找找|我想听|我想唱|适合|演唱|作品|曲目|歌曲|唱段|咏叹调|一首|一些|[的找唱听有吗，。？\s]/g,"");
  if(rest||voice&&filter!=="all"&&filter!==voiceNames[voice])return null;
  return {query:composers[name],voice:voice?voiceNames[voice]:filter,label:[name,voice].filter(Boolean).join(" · ")};
}
// Only reviewed editions may supply a same-origin download. Library links stay external.
function localScore(item){
  const s=item.score, path=item.downloadUrl;
  return s?.format==='pdf' && s.rights_status==='public_domain_verified'
    && s.rights_basis && s.rights_checked_at && s.territories?.length && item.scorePages>0
    && /^data\/scores\/[a-z0-9-]+\.pdf$/.test(path) && s.file_url==='https://operalirico.github.io/Opera-Lirico/'+path
    ? path : '';
}
function externalPDF(item){
  const s=item.score;
  if(s?.rights_status!=='link_only'||s.format!=='pdf')return '';
  const url=Opera.safeLink(s.file_url);
  return /^https:\/\/(?:archive\.org\/download\/|www\.mutopiaproject\.org\/ftp\/).+\.pdf(?:#page=\d+)?$/.test(url)?url:'';
}
function scoreCategory(item){
  if(item.scoreType)return item.scoreType;
  if(item.section==='歌剧咏叹调'||item.section==='古典咏叹调')return 'aria';
  if(item.section?.includes('歌曲')||item.kind==='艺术歌曲')return 'song';
  return '';
}
function relatedOpera(item){
  if(!item.work||item.inVolume||item.scoreType==='opera')return null;
  const work=normalizeSearch(item.work.split('·')[0]);
  const author=normalizeSearch(item.composer?.split('·')[0]);
  return libraryScores.find(op=>op.scoreType==='opera'&&normalizeSearch(op.title)===work&&normalizeSearch(op.composer)===author);
}
function librarySearch(item){
  const title=item.title.replace(/["\\]/g,'').trim();
  const author=cleanName(item.composer||'').split('·')[0].trim().split(/\s+/).pop().replace(/["\\]/g,'');
  const q=`mediatype:texts AND title:"${title}"${author?' AND creator:"'+author+'"':''}`;
  return `<a class="sheet-link" href="https://archive.org/search?query=${encodeURIComponent(q)}" target="_blank" rel="noopener noreferrer">按曲名查馆藏 ↗</a>`;
}
// These are page references into one verified volume, never extra editions.
function vocalEntries(){
  return libraryScores.flatMap(opera=>{
    if(opera.scoreType!=='opera'||!Array.isArray(opera.vocalEntries))return [];
    return opera.vocalEntries.filter(cue=>cue.editionSha256===opera.scoreSha256
      && Number.isInteger(cue.startPage)&&cue.startPage>0&&cue.startPage<=opera.scorePages
      && typeof cue.title==='string'&&Array.isArray(cue.aliases)).map(cue=>({
        title:cue.title,titleZh:cue.aliases[0],aliases:cue.aliases,voice:cue.voice,startPage:cue.startPage,
        work:opera.title,composer:opera.composer,section:'全剧谱中的唱段',kind:'歌剧选段',
        scoreOnly:true,inVolume:true,scoreType:'aria',score:opera.score
      }));
  });
}
function updateLibraryCount(){
  const local=repertoire.filter(localScore).length;
  const external=repertoire.filter(externalPDF).length;
  $('#repertoireCount').textContent=`本站 ${local} 份 · 馆藏 ${external} 份${archiveLoaded?' · 唱词归档 '+archiveCount+' 首':''}`;
}
function mergeLibrary(){
  for(const entry of libraryScores){
    if(entry.archiveSource){
      const target=repertoire.find(i=>i.textSource===entry.archiveSource&&i.title===entry.title&&i.composer===entry.composer);
      if(target&&!target.score)Object.assign(target,{score:entry.score,scorePages:entry.scorePages,
        scoreType:entry.scoreType,section:entry.section,aliases:[...(target.aliases||[]),...(entry.aliases||[])]});
    }else if(!repertoire.some(i=>i.editionId===entry.editionId))repertoire.push(entry);
  }
  updateLibraryCount();
}
async function ensureLibrary(){
  if(!repertoireLoaded||libraryLoaded||libraryLoading)return;
  libraryLoading=true;
  try{
    const data=await Opera.get('data/vocal_scores.json');
    if(!Array.isArray(data.items))throw Error('Missing editions');
    libraryScores=data.items.filter(i=>i?.editionId&&i.title&&i.composer&&i.scoreOnly&&externalPDF(i));
    for(const ref of data.references||[]){
      if(ref.scoreType==='piano'&&ref.score?.rights_status==='link_only'&&ref.score?.source_url==='https://archive.org/details/'+ref.editionId?.slice(3)&&!ref.downloadUrl&&!ref.score.file_url)libraryScores.push(ref);
    }
    libraryLoaded=true;
    libraryFailed=false;
    mergeLibrary();
  }catch(error){
    libraryFailed=true;
  }finally{
    libraryLoading=false;
    renderMusicSearch($('#musicSearchInput').value);
  }
}
function scoreLink(item,compact=false){
  const s=item.score;
  const local=localScore(item);
  const library=externalPDF(item);
  const url=local||(library&&Number.isInteger(item.startPage)?library+'#page='+item.startPage:library)||Opera.safeLink(s?.source_url||item.scoreUrl);
  if(!url)return '';
  const label=local?'打开 PDF':library&&item.inVolume?'第 '+item.startPage+' 页':library?'馆藏 PDF':s?.source_name==='IMSLP'?'IMSLP 取谱':'查看谱源';
  const icon='<svg aria-hidden="true" width="17" height="19" viewBox="0 0 18 20" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M3 1h8l4 4v14H3zM11 1v5h4M6 10h6M6 13h6"/></svg>';
  return `<a class="sheet-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer" aria-label="${label} · ${esc(item.title)}（新窗口）">${local?icon:''}${compact&&local?'PDF':label}${local?'':' ↗'}</a>`;
}
function hasReader(item){
  return Boolean(item.studyId && localScore(item) && window.openScoreStudy);
}
function studyButton(item, compact=false){
  return hasReader(item)
    ? `<button type="button" class="study-launch" data-study="${esc(item.studyId)}" aria-label="在线读谱 · ${esc(item.title)}">${compact?'读谱':'在线读谱'}</button>` : '';
}
function musicRow(item){
  const author=cleanName(item.composer||'').split(' · ')[0];
  const note=item.inVolume?item.work+' · '+item.score.edition_title:item.scoreType==='opera'?item.score.edition_title.split(' · ')[0]:item.scoreOnly?item.work:'';
  const chinese=item.titleZh||(item.scoreType==='opera'&&item.aliases?.[0]);
  return `<div class="music-row">
    <button type="button" class="music-feature-item" data-suggest="${esc(item.title)}"><strong>${chinese?esc(chinese)+' · ':''}${esc(item.title)}</strong><span>${esc([author,note].filter(Boolean).join(' · '))}</span></button>
    ${studyButton(item,true)}${scoreLink(item,true)}
  </div>`;
}
function musicScore(item){
  const link=scoreLink(item);
  const opera=relatedOpera(item);
  const related=opera?`<a class="sheet-link" target="_blank" rel="noopener noreferrer" href="${esc(externalPDF(opera))}">${esc(opera.title)} · ${esc(opera.score.edition_title.split(' · ')[0])} ↗</a>`:'';
  if(!link)return `<div class="music-score">${related||librarySearch(item)}</div>`;
  const s=item.score;
  const path=localScore(item);
  const editions=Opera.safeLink(item.scoreUrl);
  const source=Opera.safeLink(s?.source_url);
  const credits=[];
  if(source&&(path||s.format==='pdf')){
    const name=[s.source_name,s.source_name==='IMSLP'&&s.publisher,s.publication_year&&s.publication_year+' 年版'].filter(Boolean).join(' · ');
    credits.push(`<a href="${esc(source)}" target="_blank" rel="noopener noreferrer">${esc(name)}</a>`);
  }
  if(editions&&s&&editions!==source)credits.push(`<a href="${esc(editions)}" target="_blank" rel="noopener noreferrer">IMSLP 其他版本</a>`);
  const study=studyButton(item);
  const volume=item.volume;
  if(path && source && volume?.excerptSha256===item.scoreSha256 && opera &&
     opera.editionId===volume.id && opera.scoreSha256===volume.volumeSha256 && opera.score.source_url===source){
    credits[0]=`<a href="${esc(source)}" target="_blank" rel="noopener noreferrer">${esc(s.source_name)}</a>　选段在全剧原文件第 ${esc(volume.sourcePages.join('–'))} 页`;
    credits.push(`第 ${esc(volume.act)} 幕 · ${esc(volume.scene)} · ${esc(volume.roles.join('、'))}`);
  }
  return `<div class="music-score">
    <div><strong>${esc(s?.edition_title||'乐谱')}${item.scorePages?' · '+esc(item.scorePages)+' 页':''}</strong>
      ${item.inVolume?'<p>人声从 PDF 第 '+item.startPage+' 页进入。若打开后停在封面，请手动跳页。</p>':''}
      ${credits.length?`<p>${credits.join('　')}</p>`:''}${related}</div>
    <div class="sheet-actions">${study}${link}${path?`<a class="sheet-save" href="${esc(path)}" download aria-label="下载 PDF · ${esc(item.title)}">下载 PDF</a>`:''}</div>
  </div>`;
}
document.addEventListener('click',event=>{
  const button=event.target.closest('.study-launch[data-study]');
  if(!button)return;
  const item=repertoire.find(t=>t.studyId===button.dataset.study && localScore(t));
  if(item && localScore(item) && Opera.safeLink(item.score.source_url))window.openScoreStudy?.(item);
});
function renderMusicSearch(rawQuery){
  const target=$('#musicSearchResults');
  const selectedVoice=$('#musicVoiceFilter')?.value||'all';
  const intent=musicIntent(rawQuery.trim(),selectedVoice);
  const query=intent?.query||rawQuery.trim();
  const voiceFilter=intent?.voice||selectedVoice;
  const studyOnly=$('#musicStudyOnly')?.checked;
  const pdfOnly=studyOnly||$('#musicPdfOnly')?.checked;
  const visibleRepertoire=repertoire.concat(vocalEntries()).filter(item=>matchesVoiceFilter(item,voiceFilter)
    &&(musicCategory==='all'||scoreCategory(item)===musicCategory)&&(!pdfOnly||localScore(item))
    &&(!studyOnly||hasReader(item)));
  if(studyOnly&&!visibleRepertoire.length&&repertoireLoaded){
    target.innerHTML='<div class="music-empty">当前筛选下没有可在线读谱的作品。请切换分类、声部或取消读谱筛选。</div>';
    return;
  }
  if(query&&!pdfOnly){ensureArchive();ensureCandidates();}
  if(!query){
    if(!repertoireLoaded){target.innerHTML='<p class="quiet">正在读取曲库…</p>';return;}
    if(!visibleRepertoire.length){
      const empty=libraryLoading?'正在读取馆藏…':libraryFailed?'暂时无法连接馆藏，请稍后重试。':pdfOnly?'当前筛选下没有本站乐谱。取消“只看本站 PDF”可查看馆藏。':'当前分类没有匹配曲目。请切换分类或声部。';
      target.innerHTML=`<div class="music-empty">${empty}</div>`;
      return;
    }
    const groups=[...new Set(visibleRepertoire.filter(item=>item.section).map(item=>item.section))];
    if(voiceFilter!=='all'&&visibleRepertoire.some(item=>!item.section))groups.push('归档曲目');
    const featured=groups.map(group=>{
      const items=visibleRepertoire.filter(item=>(item.section||'归档曲目')===group).sort((a,b)=>(a.priority||999)-(b.priority||999));
      return items.length?'<section class="music-feature-group"><h3>'+esc(group)+'</h3><div class="music-feature-list">'+items.map(musicRow).join('')+'</div></section>':'';
    }).join('');
    const hint=musicCategory==='piano'?'馆藏目录仅提供原站入口，使用前请核对版本及所在地版权。':studyOnly?'点「读谱」翻页、放大，或点 PDF 查看完整文件。':libraryFailed?'馆藏暂时无法载入，仍可使用本站乐谱。':musicCategory==='opera'?
      `${visibleRepertoire.length} 部歌剧 · 馆藏原版文件较大，建议使用无线网络。`:
      '点曲名查看版本，点 PDF 直接看谱。';
    target.innerHTML=`<p class="result-meta">${hint}</p>`+featured;
    return;
  }
  if(!repertoireLoaded){
    target.innerHTML='<div class="music-empty">正在载入曲目资料，请稍候。</div>';
    return;
  }
  const terms=query.split(/[\/,，、;；|]+/).map(normalizeSearch).filter(Boolean);
  const evaluated=visibleRepertoire.map(item=>matchItem(item,terms)).filter(Boolean);
  const candidateMatches=intent||pdfOnly||musicCategory!=='all'?[]:repertoireCandidates.filter(item=>{
    const names=[item.title,item.work,item.composer,...(Array.isArray(item.aliases)?item.aliases:[])].map(normalizeSearch).filter(Boolean);
    return terms.every(term=>names.some(name=>name.includes(term)||term.includes(name)));
  }).slice(0,8);
  const main=evaluated.filter(entry=>entry.nameScore>0)
    .sort((a,b)=>b.nameScore-a.nameScore||(a.item.priority||9999)-(b.item.priority||9999)||a.item.title.localeCompare(b.item.title));
  const extra=evaluated.filter(entry=>!entry.nameScore)
    .sort((a,b)=>((b.text&&b.text.count)||0)-((a.text&&a.text.count)||0)||a.item.title.localeCompare(b.item.title));
  if(!evaluated.length&&!candidateMatches.length){
    if(studyOnly){
      target.innerHTML=`<div class="music-empty">“${esc(query)}”没有匹配的在线读谱版本。取消读谱筛选可查找其他版本。</div>`;
      return;
    }
    if(pdfOnly){
      target.innerHTML=`<div class="music-empty">没有找到与“${esc(query)}”匹配的本站 PDF。取消筛选可查看馆藏、外部谱源和唱词。</div>`;
      return;
    }
    const near=visibleRepertoire.map(item=>({item,sim:editDistance(normalizeSearch(query),itemNorm(item).title,6)}))
      .filter(entry=>entry.sim<=6).sort((a,b)=>a.sim-b.sim).slice(0,5);
    target.innerHTML=`<div class="music-empty"><strong>未找到“${esc(query)}”</strong><p>${near.length?'你可能想找：'+near.map(entry=>`<button type="button" class="search-chip" data-suggest="${esc(entry.item.title)}">${esc(entry.item.title)}</button>`).join(' '):'请尝试缩短关键词，或使用作品名称、作曲家姓名进行搜索。'}</p></div>`;
    return;
  }
  const shown=main.length?main.slice(0,12):extra.slice(0,12);
  const chips=[...new Set(shown.flatMap(entry=>[cleanName(entry.item.composer),cleanName(entry.item.work)]).filter(value=>value&&value.length<=38))].slice(0,4);
  const bits=intent?[esc(intent.label)]:[];
  if(!pdfOnly&&!archiveLoaded)bits.push(archiveLoading?'正在载入完整曲库…':(archiveFailed?'完整曲库载入失败':'完整曲库尚未载入'));
  bits.push(main.length?`作品名称或别名匹配 ${main.length} 首`:(extra.length?`歌词中匹配 ${extra.length} 首`:'未匹配到作品名称或别名'));
  if(main.length>shown.length)bits.push(`先看前 ${shown.length} 首`);
  if(main.length&&extra.length)bits.push(`另有 ${extra.length} 首在歌词中匹配`);
  if(candidateMatches.length)bits.push(`${candidateMatches.length} 条相关线索`);
  if(!pdfOnly&&candidatesLoading)bits.push('正在查找相关作品…');
  const head=`<p class="result-meta">${bits.join(' · ')}${chips.length&&shown.length?' · 接着搜：':''}${shown.length?chips.map(value=>`<button type="button" class="search-chip" data-suggest="${esc(value)}">${esc(value)}</button>`).join(' '):''}</p>`;
  const cards=shown.map(entry=>{
    const item=entry.item;
    const plain=(item.text||'').replace(/\s+/g,' ').trim();
    const preview=plain.slice(0,110);
    const hasMore=(item.text||'').trim().length>110;
    const readLink=plain?googleReadUrl(item):'';
    const summary=summaryOf(item);
    const tags=[item.titleZh||(item.scoreType==='opera'&&item.aliases?.[0]),item.kind,item.voice].filter(value=>value&&value!=='待分类');
    return `<article class="music-result">
   ${tags.length?`<div class="music-result-top">${tags.map(value=>`<span class="music-kind">${esc(value)}</span>`).join('')}</div>`:''}
   <h3>${esc(item.title)}</h3>
   <p class="music-byline">${esc(bylineOf(item))}</p>
   ${musicScore(item)}
   ${localScore(item)==='data/scores/una-furtiva-lagrima.pdf'?'<p><a class="doc-link" href="study/lagrima/">读谱手记 · 前奏的四处标记与第一句唱词 →</a></p>':''}
   ${item.scoreOnly?'':`
   <div class="music-text"><div class="music-text-label">作品原文 · ${esc(languageLabel(item.language))}</div><p class="lyrics lyrics-preview">${plain?esc(preview)+(hasMore?'…':''):'原文暂未收录，先查看作品信息与来源说明。'}</p>${hasMore?`<div class="lyrics-full" hidden><p class="lyrics">${esc(item.text).replace(/\n/g,'<br>')}</p></div><button type="button" class="lyrics-toggle" data-open="0" >展开完整文本</button>`:''}</div>
   <div class="music-reading"><div><span class="music-text-label">原文发音</span><p>打开 Google 翻译后，点击扬声器即可收听原文发音。</p></div>${readLink?'<a class="reading-link" href="'+esc(readLink)+'" target="_blank" rel="noopener noreferrer" >收听原文发音</a>':'<span class="score-unavailable">'+(plain?'文本较长，无法直接生成朗读':'原文未收录，暂不提供朗读')+'</span>'}</div>
   ${summary?`<p class="music-meaning"><strong>大意：</strong>${esc(summary)}</p>`:''}
   <div class="music-source"><span>${esc(sourceNoteOf(item))}</span>${item.attributionNote?`<p class="music-match-line">${esc(item.attributionNote)}</p>`:''}</div>
   `}
 </article>`;
  }).join('');
  const extraBlock=(main.length&&extra.length)?`<details class="music-extra"><summary>歌词中也有匹配：${extra.length} 首（展开查看对应句子）</summary><div class="music-extra-body">${extra.slice(0,12).map(entry=>{const item=entry.item;const line=entry.text?entry.text.line:'';return `<div class="music-extra-row"><strong>${esc(item.title)}</strong><span class="music-byline">${esc(bylineOf(item))}</span><p class="music-match-line">${esc(line)}</p><button type="button" class="search-chip" data-suggest="${esc(item.title)}" >查看完整文本</button></div>`;}).join('')}${extra.length>12?`<p class="music-match-line">另有 ${extra.length-12} 首未显示。可增加关键词缩小范围。</p>`:''}</div></details>`:'';
  const candidateBlock=candidateMatches.length?'<section class="music-extra"><h3>相关作品线索（'+candidateMatches.length+'条）</h3><p class="music-match-line">这些名称也可能是整部作品或剧本的标题，暂未列入曲库。</p>'+candidateMatches.map(item=>'<article class="music-extra-row"><strong>'+esc(item.title||item.work||'未命名候选')+'</strong><span class="music-byline">'+esc([cleanName(item.composer),cleanName(item.work)].filter(Boolean).join(' · '))+'</span><p class="music-match-line">'+esc(item.kind||'声乐曲目候选')+' · '+esc(item.review_status||'pending')+'</p>'+(item.candidate_reason?'<p class="music-match-line">'+esc(item.candidate_reason)+'</p>':'')+(item.textSource?'<a class="reading-link" href="'+esc(item.textSource)+'" target="_blank" rel="noopener noreferrer">查看原始来源</a>':'')+'</article>').join('')+'</section>':'';
  target.innerHTML=head+cards+extraBlock+candidateBlock;
  if (window.mountRolePractice) target.querySelectorAll("article.music-result").forEach((card,i)=>{
    const item=shown[i]?.item;
    if (!item?.textRoles || !item.text || !item.textSource || !Array.isArray(item.textRoles)) return;
    const rows=[];
    let speaker;
    for(const line of item.text.split("\n")){
      if (item.textRoles.includes(line)) speaker=line;
      else if (line.trim() && speaker) rows.push({speaker,text:line});
      else return;
    }
    const panel=document.createElement("details");
    panel.className="music-text";
    const summary=document.createElement("summary");
    summary.textContent="分角色背词";
    summary.style.cssText="cursor:pointer;min-height:44px;line-height:44px;font-weight:600";
    const exercise=document.createElement("div");
    if (!window.mountRolePractice(exercise,rows)) return;
    const link=document.createElement("a");
    link.className="reading-link";
    link.href=Opera.safeLink(item.textSource);
    link.target="_blank";link.rel="noopener noreferrer";
    link.textContent="核对剧本原文 ↗";
    const help=document.createElement("p");
    help.textContent="按剧本选段练习。谱面上的重复和分声部请以所读版本为准。";
    panel.append(summary,exercise,help,link);
    card.querySelector(".music-text")?.before(panel);
  });
}
async function loadRepertoire(){
  try{
    const data=await Opera.get('data/repertoire.json');
    repertoire=data.items||[];
    repertoireLoaded=true;
    updateLibraryCount();
    if(!$('#music-library').hidden){ensureLibrary();ensureArchive();}
    renderTiles();
    renderMusicSearch($('#musicSearchInput').value);
    if(location.hash.startsWith('#music-library/'))openLinkedStudy();
  }catch(error){
    repertoireLoaded=false;
    console.warn('[repertoire] load failed',error);
    $('#musicSearchResults').innerHTML='<div class="music-empty">暂时无法载入曲目资料。<button type="button">重新载入</button></div>';
    $('#musicSearchResults button').onclick=event=>{
      event.currentTarget.disabled=true;
      loadRepertoire();
    };
  }
}
/* 归档曲目在进入曲库板块时自动载入；首页首屏仍保持轻量，完整曲库按需展示。 */
function ensureCandidates(){
  if(!document.querySelector('[data-include-candidates]')||candidatesLoaded||candidatesLoading||candidatesFailed)return;
  loadRepertoireCandidates();
}
async function loadRepertoireCandidates(){
  candidatesLoading=true;
  try{
    const response=await fetch(new URL('data/repertoire_candidates.json',sourceRoot),{cache:'no-store'});
    if(!response.ok)throw new Error('HTTP '+response.status);
    const data=await response.json();
    repertoireCandidates=Array.isArray(data.items)?data.items:[];
    candidatesLoaded=true;
    renderMusicSearch($('#musicSearchInput').value);
  }catch(error){
    candidatesFailed=true;
    console.warn('[repertoire candidates] load failed',error);
  }finally{candidatesLoading=false;}
}
function ensureArchive(){
  if(archiveLoaded||archiveLoading||archiveFailed||!repertoireLoaded)return;
  loadArchive();
}
async function loadArchive(){
  if(archiveLoaded||archiveLoading)return;
  archiveLoading=true;
  try{
    const data=await Opera.get('data/repertoire_archive.json');
    const incoming=(data.items||[]).filter(item=>item&&String(item.title||'').trim());
    const known=new Set(repertoire.map(item=>normalizeSearch(item.title||'')+'|'+normalizeSearch(cleanName(item.composer||''))));
    const merged=incoming.filter(item=>{
      const key=normalizeSearch(item.title||'')+'|'+normalizeSearch(cleanName(item.composer||''));
      if(known.has(key))return false;
      known.add(key);return true;
    });
    archiveCount=merged.length;
    repertoire=repertoire.concat(merged);
    archiveLoaded=true;
    mergeLibrary();
    renderTiles();
    renderMusicSearch($('#musicSearchInput').value);
  }catch(error){
    archiveFailed=true;
    renderMusicSearch($('#musicSearchInput').value);
  }finally{
    archiveLoading=false;
  }
}

/* ---------- panels ---------- */
const homeTitle=document.title;
const panelNames=['open-calls','music-library','conservatori','opera-academies','planner'];
function openPanel(name,{scroll=true}={}){
  const target=document.getElementById(name);
  if(!panelNames.includes(name)||!target)return;
  $$('.panel').forEach(panel=>{panel.hidden=panel!==target;});
  $('#front').hidden=true;
  $('#weekly').hidden=true;
  if(name==='music-library'&&!location.hash.startsWith('#music-library/')){
    // Start on the piano catalogue on a change of subject. Keep manual tab choices on return.
    const piano=Opera.fits({disciplines:['piano']})&&!Opera.fits({disciplines:['vocal']});
    if(piano!==openedPianoLibrary){
      openedPianoLibrary=piano;
      selectMusicCategory(piano?'piano':'all');
      $('#musicSearchInput').value='';
      renderMusicSearch('');
    }
  }
  if(name==='music-library'){ensureLibrary();ensureArchive();ensureCandidates();}
  if(name==='planner')Opera.renderPlans();
  document.title=target.querySelector('h2').textContent+'｜OperaLab.';
  markNavigation(name);
  if(scroll)focusSection(target);
}
function backToTiles(){
  $$('.panel').forEach(panel=>{panel.hidden=true;});
  $('#front').hidden=false;
  $('#weekly').hidden=false;
  markNavigation('');
  document.title=homeTitle;
  focusSection($('#top'));
}
function markNavigation(name){
  $$('.mast nav a, .plan-nav').forEach(a=>{
    if(name ? a.dataset.open===name : a.getAttribute('href')==='./')a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  });
}
function focusSection(target){
  if(!target)return;
  target.tabIndex=-1;
  target.focus({preventScroll:true});
  target.scrollIntoView({block:'start',behavior:'instant'});
}
function openLinkedStudy(){
  if(!repertoireLoaded||$('.study-reader[open]'))return;
  const hash=location.hash;
  const [,id,raw]=hash.split('/');
  const page=Number(raw);
  const item=repertoire.find(i=>i.studyId===id && hasReader(i) && Opera.safeLink(i.score.source_url)
    && Opera.studyLink(i,page)===hash);
  if(!item){
    const note=$('#studyLinkStatus');
    note.textContent='无法核对这个乐谱版本或页码，请在曲库中重新选择。';
    note.hidden=false;
    focusSection($('#music-library'));
    return;
  }
  window.openScoreStudy(item,null,{page,hash});
}
function route(){
  const reader=$('.study-reader[open]');
  if(reader && reader.dataset.route!==location.hash)reader.close();
  $('#studyLinkStatus').hidden=true;
  const [name,encoded]=location.hash.slice(1).split('/');
  if(!name||name==='top'){backToTiles();return;}
  if(name==='share-call'){backToTiles();$('#share-call').open=true;focusSection($('#share-call'));return;}
  if(['tiles','weekly','study','board'].includes(name)){backToTiles();focusSection(document.getElementById(name));return;}
  if(!panelNames.includes(name)){
    if(['europeDirectory','consGroups'].includes(name)){
      openPanel('conservatori',{scroll:false});
      focusSection(document.getElementById(name));
    }
    return;
  }
  openPanel(name,{scroll:!encoded});
  if(!encoded)return;
  if(name==='music-library'){openLinkedStudy();return;}
  if(name==='conservatori'&&encoded.startsWith('europe:')){
    const item=europeInstitutions.find(x=>'europe:'+x.id===encoded);
    if(!item)return;
    europeQuery='';europeCountry='all';
    $('#europeSearchInput').value='';
    $('#europeCountryFilter').value='all';
    renderEuropeInstitutions();
    const card=document.getElementById('record-'+encoded);
    if(card){card.closest('details').open=true;focusSection(card);}
    return;
  }
  if(!callsReady)return;
  let id;
  try{id=decodeURIComponent(encoded);}catch{id='';}
  if(name==='open-calls')resetCalls();
  if(name==='conservatori'||name==='opera-academies'){
    const academy=name==='opera-academies';
    if(academy){
      academyQuery='';academyDateOnly=false;$('#academySearchInput').value='';
      $('#academyDateOnly').setAttribute('aria-pressed','false');renderAcademies();
    }else{
      consQuery='';consDateOnly=false;consLevelFilter=consAudienceFilter='all';
      $('#consSearchInput').value='';$('#consLevelFilter').value=$('#consAudienceFilter').value='all';
      $('#consDateOnly').setAttribute('aria-pressed','false');renderConservatori();
    }
  }
  if(id && !document.getElementById('record-'+(name==='open-calls'?id.replace(/^school:/,'listing:'):id))?.getClientRects().length)Opera.selectSubject('');
  const card=document.getElementById('record-'+(name==='open-calls'?id.replace(/^school:/,'listing:'):id));
  if(card&&card.closest('.panel')?.id===name){
    if(card.matches('details'))card.open=true;
    if(card.querySelector('.requirements'))card.querySelector('.requirements').open=true;
    focusSection(card);
  }else focusSection(document.getElementById(name));
}
function visit(path){
  if(location.hash!==path) history.pushState(null,'',path||location.pathname+location.search);
  route();
}
window.addEventListener('popstate',route);

/* ---------- open calls ---------- */
function publishedOpportunity(record){
  record=Opera.application(record);
  if(record.publication_status!=='published'||record.review_status!=='verified'||record.publisher_status!=='official')return null;
  if(!Opera.trusted(record)||['closed','preview','cancelled','withdrawn'].includes(record.registration_status))return null;
  if(!Opera.safeLink(record.announcement_url)||record.application_open_at&&Date.parse(record.application_open_at)>Date.now())return null;
  record={...record,title_zh:Opera.auditionText(record.title_zh),notes:Opera.auditionText(record.notes),
    eligibility_summary:Opera.auditionText(record.eligibility_summary)};
  const dateOnly=!record.application_deadline_at&&Boolean(record.application_deadline_date);
  const deadline=record.application_deadline_at||record.application_deadline_date||null;
  if(dateOnly&&(!/^\d{4}-\d{2}-\d{2}$/.test(deadline)||!Number.isFinite(Date.parse(deadline))||new Date(deadline).toISOString().slice(0,10)!==deadline))return null;
  if(deadline&&(dateOnly?deadline<Opera.localDay(record):!Number.isFinite(Date.parse(deadline))||Date.parse(deadline)<Date.now()))return null;
  const categories={music_competition:'音乐比赛',music_call:'音乐招募',opera_role:'歌剧试镜',choir:'合唱团招募',vocal_competition:'国际声乐比赛',young_artist:'青年艺术家项目',conservatory_admission:'音乐学院招生',academy:'歌剧学院',theatre_recruitment:'剧院招聘',faculty_recruitment:'院校招聘',concert_performance:'音乐会与演出',other_vocal:'声乐机会'};
  const voices=(Opera.fits({disciplines:['vocal']})?record.voice_types||[]:[]).filter(v=>v!=='unspecified').map(v=>({soprano:'女高音',mezzo_soprano:'女中音',contralto:'女低音',countertenor:'假声男高音',tenor:'男高音',baritone:'男中音',bass:'男低音',all_voices:'不限声部',unspecified:'声部未注明'}[v]||v));
  const ageLabel=record.age_min!=null&&record.age_max!=null?`年龄要求：${record.age_min}–${record.age_max} 岁`:
    record.age_min!=null?`年龄要求：至少 ${record.age_min} 岁`:record.age_max!=null?`年龄要求：不超过 ${record.age_max} 岁`:'';
  const audition=record.audition_start_at||record.audition_start_date;
  const event=audition||record.performance_start_at||record.performance_start_date;
  const eventEnd=audition?record.audition_end_at||record.audition_end_date:record.performance_end_at||record.performance_end_date;
  const eventLabel=record.opportunity_type==='young_artist'&&record.performance_start_at?'培训日期':['music_competition','vocal_competition'].includes(record.opportunity_type)?'比赛日期':!audition&&event?'演出日期':
    ['opera_role','choir','theatre_recruitment','young_artist'].includes(record.opportunity_type)?'试镜日期':'活动日期';
  const eventDate=value=>value.includes('T')?formatDate(value):formatDateOnly(value);
  const details=[record.eligibility_summary,voices.length?`声部：${voices.join('、')}`: '',ageLabel,record.fee_eur!=null?(record.fee_eur===0?'报名费：免费':`报名费：€${record.fee_eur}`):'',event?`${eventLabel}：${eventDate(event)}${eventEnd&&eventEnd.slice(0,10)!==event.slice(0,10)?' 至 '+eventDate(eventEnd):''}`: '',record.notes?`说明：${record.notes}`: ''].filter(Boolean);
  const imageCandidate=record.poster_image_url||record.institution_image_url||'';
  const imageAllowed=['official_provided','permission_granted','public_domain'].includes(record.image_rights_status);
  let imageUrl='',imageSourceUrl='';
  if(imageAllowed){try{const parsed=new URL(imageCandidate);if(parsed.protocol==='https:')imageUrl=parsed.href;}catch(error){}}
  try{const source=new URL(record.image_source_url||'');if(['https:','http:'].includes(source.protocol))imageSourceUrl=source.href;}catch(error){}
  const evidence=(record.evidence||[]).filter(item=>item&&typeof item.url==='string'&&/^https:\/\//i.test(item.url)&&String(item.excerpt||'').trim()).filter(item=>Opera.safeLink(item.url)).map(item=>({url:item.url,excerpt:publicExcerpt(item.excerpt).slice(0,320),checkedAt:item.checked_at||'',pdfPage:Number.isInteger(item.pdf_page)?item.pdf_page:null}));
  return {id:'call:'+record.id,timezone:record.timezone,placeAliases:Opera.coursePlace(record),tracks:record.tracks,
    disciplines:Opera.subjectIds(record),record,voices,ageLabel:record.age_label_zh,feeLabel:record.fee_label_zh,warning:record.source_warning_zh,documents:record.documents,eligibility:record.eligibility_summary,notes:record.notes,eventLabel,event,eventEnd,title:record.title_zh||record.title,originalTitle:record.title_zh&&record.title_zh!==record.title?record.title:'',category:categories[record.opportunity_type]||'声乐机会',type:record.opportunity_type,voiceTypes:record.voice_types||[],ageMin:record.age_min??null,ageMax:record.age_max??null,feeEur:record.fee_eur??null,evidence,contentUpdatedAt:record.content_updated_at||null,verificationCheckedAt:record.last_verified_at||record.checked_at,place:record.location||'地点以公告为准',deadline:record.deadline_conflict?null:deadline,deadlineConflict:record.deadline_conflict,deadlineIsDateOnly:dateOnly,summary:details.join('；')||'详情请以主办方公告为准。',url:record.announcement_url,applicationUrl:record.application_url,officialPdfUrl:record.official_pdf_url,source:record.source_name,imageUrl,imageSourceUrl,imageAlt:record.image_alt_zh||((record.title_zh||record.title)+' 官方图片')};
}
function parseOpportunityIntent(raw=''){
  let terms=normalizeSearch(raw);
  const consumeAlias=aliases=>{
    for(const alias of aliases.slice().sort((a,b)=>b.length-a.length)){
      const term=normalizeSearch(alias);
      if(/[\u3400-\u9fff]/.test(term)){
        if(terms.includes(term)){terms=terms.replace(term,' ');return true;}
      }else{
        const match=new RegExp('(^| )'+term+'(?= |$)','i');
        if(match.test(terms)){terms=terms.replace(match,' ');return true;}
      }
    }
    return false;
  };
  const intent={type:null,voice:null,age:null,free:false,terms};
  const voiceAliases=[
    ['mezzo_soprano',['女中音','mezzo soprano','mezzosoprano']],
    ['countertenor',['假声男高音','反男高音','countertenor','controtenore']],
    ['soprano',['女高音','soprano','soprani']],
    ['contralto',['女低音','contralto']],
    ['tenor',['男高音','tenor','tenore','tenori']],
    ['baritone',['男中音','baritone','baritono','baritoni']],
    ['bass',['男低音','bass','basso','bassi']]
  ];
  for(const [voice,aliases] of voiceAliases){
    if(consumeAlias(aliases)){intent.voice=voice;break;}
  }
  const typeAliases=[
    ['vocal_competition',['声乐比赛','歌唱比赛','比赛','competition','concorso','concours','wettbewerb']],
    ['choir',['合唱团招募','合唱团','coro','choir','chorus']],
    ['opera_role',['歌剧角色试镜','歌剧角色试唱','歌剧角色','歌剧试镜','歌剧试唱','试镜','试唱','auditions','audition','audizioni','audizione','casting']],
    ['academy',['歌剧学院','academy','accademia']],['young_artist',['青年艺术家项目','青年艺术家','young artist','yap']],['concert_performance',['音乐会','演出']],['theatre_recruitment',['剧院招聘']],['faculty_recruitment',['院校招聘','高校招聘','faculty jobs']],
    ['conservatory_admission',['音乐学院招生','学院招生','入学考试','admission','ammissione']]
  ];
  for(const [type,aliases] of typeAliases){
    if(consumeAlias(aliases)){intent.type=type;break;}
  }
  const range=String(raw).match(/(?<!\d)(\d{1,2})\s*(?:-|–|至|到)\s*(\d{1,2})\s*(?:岁|anni|years?\s*old)/i);
  const single=String(raw).match(/(?<!\d)(\d{1,2})\s*(?:岁|anni|years?\s*old)/i);
  if(range&&Number(range[2])>=Number(range[1])){
    intent.age={min:Number(range[1]),max:Number(range[2])};
    terms=terms.replace(normalizeSearch(range[0]),' ');
  }else if(single){
    intent.age={min:Number(single[1]),max:Number(single[1])};
    terms=terms.replace(normalizeSearch(single[0]),' ');
  }
  intent.free=consumeAlias(['免费','免报名费','free','gratis','no fee']);
  terms=terms.replace(/意大利/g,'italia').replace(/适合|寻找|查找|有没有|我想要|我想找|机会|项目|岁|anni|years old/g,' ');
  intent.terms=normalizeSearch(terms);
  return intent;
}
function ageMatchesOpportunity(age,opportunity){
  if(!age||opportunity.ageMin==null&&opportunity.ageMax==null)return true;
  return (opportunity.ageMin==null||age.min>=opportunity.ageMin)
    &&(opportunity.ageMax==null||age.max<=opportunity.ageMax);
}
function verificationDateNote(value){
  return value&&Number.isFinite(Date.parse(value))?'<p class="opportunity-updated">查阅于 '+esc(formatVerificationDate(value))+'</p>':'';
}
function renderCalls(){
  const now=Date.now();
  const showVoices=Opera.fits({disciplines:['vocal']});
  const searchBox=$('#query');
  if(searchBox&&!searchBox.dataset.editorHint)searchBox.placeholder=showVoices?'搜专业、城市、试镜或院校':'搜索岗位、比赛、城市或院校';
  const managedSchoolSources=new Set(opportunities.filter(o=>publishedOpportunity(o)&&['young_artist','conservatory_admission'].includes(o.opportunity_type)).map(o=>o.source_url));
  const derived=conservatoriData.filter(c=>c.manual_status==='open'&&!managedSchoolSources.has(c.manual_source||c.url)).map(c=>{
    const iso=schoolDeadline(c);
    if(!iso||iso<romeTodayDate()||!Opera.safeLink(c.manual_source||c.url))return null;
    return {
      id:'school:'+c.number,school:c.number,
      title:`${c.city} · ${c.school}`,
      eligibility:[...(c.zh?.r||[]),...(c.zh?.notes||[])].join(' '),evidence:(manualNotes[c.number]?.evidence||[]).map(e=>({...e,checkedAt:e.checked_at})),
      feeLabel:manualNotes[c.number]?.fee_label_zh,ageLabel:manualNotes[c.number]?.age_label_zh,
      category:c.number>=300?'歌剧院培训':'学院报名中',
      type:'conservatory_admission',
      voiceTypes:[],
      place:c.city,
      deadline:iso,
      deadlineIsDateOnly:true,
      summary:[c.zh?.d?.[0],c.zh?.x?.[0],...(c.zh?.r||[]),...(c.zh?.notes||[])].filter(Boolean).join(' '),
      url:c.manual_source||c.url,applicationUrl:manualNotes[c.number]?.application_url,
      source:'学院官网', verificationCheckedAt:manualNotes[c.number]?.checked_at
    };
  }).filter(Boolean);
  const verified=opportunities.map(publishedOpportunity).filter(Boolean);
  const merged=[...derived,...verified].sort((a,b)=>{
    if(!a.deadline&&!b.deadline)return 0;
    if(!a.deadline)return 1;
    if(!b.deadline)return -1;
    return Date.parse(a.deadline)-Date.parse(b.deadline);
  });
  const today=romeTodayDate();
  const current=merged.filter(o=>!o.deadline||o.record?.timezone||(o.deadlineIsDateOnly?o.deadline>=today:Date.parse(o.deadline)>=now));
  for(const [id] of Opera.catalog)if(id.startsWith('call:'))Opera.catalog.delete(id);
  for(const o of current){
    const panel=o.school?(o.school>=300?'opera-academies':'conservatori'):'open-calls';
    Opera.add({...o,kind:o.category,path:'#'+panel+'/'+encodeURIComponent(o.id)});
  }
  const box=$('#opportunities');
  if(box)box.innerHTML=current.length?current.map(o=>{
    const contentUpdateNote=o.contentUpdatedAt&&Number.isFinite(Date.parse(o.contentUpdatedAt))?'<p class="opportunity-updated">官方公告更新：'+esc(formatDate(o.contentUpdatedAt))+'</p>':'';
    const sources=o.evidence?.length?`<ol>${o.evidence.map(item=>`<li><p>${esc(item.excerpt)}</p><a href="${esc(item.url)}${item.pdfPage?'#page='+item.pdfPage:''}" target="_blank" rel="noopener noreferrer">读原文 ↗</a>${item.pdfPage?` <span>PDF 第${item.pdfPage}页</span>`:''}${item.checkedAt&&item.checkedAt!==o.verificationCheckedAt?`<small>查阅于 ${esc(formatVerificationDate(item.checkedAt))}</small>`:''}</li>`).join('')}</ol>`:'';
    const session=Opera.catalog.get(o.id)?.session;
    const deadlineLabel=o.deadlineConflict?'两份简章的截止日期不一致，请先联系主办方':o.deadline?(o.record?.confirmation_required?'原公告截止：':o.title.includes('早申')?'早申截止：':'报名截止：')+Opera.deadlineLabel(o,o.deadline)+countdown(Opera.day(o.deadline)):'报名截止日期暂未公布';
    const facts = [
      ['专业',Opera.subjectLabel(o)],
      ...(showVoices&&Opera.fits(o,'vocal')?[['声部',o.voices?.length?o.voices.join('、'):'请查阅公告']]:[]),
      ...[['岗位',o.record?.role],['材料',o.record?.materials_zh],['待遇',o.record?.benefits_zh]].filter(([,v])=>v),
      ['年龄',o.ageLabel||(o.ageMin!=null&&o.ageMax!=null?o.ageMin+'–'+o.ageMax+' 岁':o.ageMin!=null?o.ageMin+' 岁起':o.ageMax!=null?'至 '+o.ageMax+' 岁':'见报名简章')],
      ['报名费',o.feeLabel||(o.feeEur==null?'见报名简章':o.feeEur===0?'免费':'€'+o.feeEur)],
      ...(o.event?[[o.eventLabel,zhDate(Opera.day(o.event))+(o.eventEnd&&Opera.day(o.eventEnd)!==Opera.day(o.event)?' 至 '+zhDate(Opera.day(o.eventEnd)):'')]]:[])
    ];
    const brief=[Opera.funding(o.record),o.feeLabel||(o.feeEur==null?'':o.feeEur===0?'免报名费':'报名费 €'+o.feeEur),o.ageLabel,o.voices?.length&&o.voices[0]!=='声部未注明'?o.voices.join('、'):''].filter(Boolean).join(' · ');
    const link=(url,caption)=>Opera.safeLink(url)?`<a class="card-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(caption)}</a>`:'';
    return `<article class="opportunity-card" id="record-${esc(o.school?'listing:'+o.school:o.id)}">
      <div class="card-top"><span class="badge">${esc(o.category)}</span>${Opera.saveButton(o.id)}</div>
      <h3>${esc(o.title)}</h3>
      <p class="deadline">${esc(Opera.statusLabel(o.record||{application_deadline_date:o.deadline}))} · ${esc(deadlineLabel)}</p>
      <p class="card-meta">${esc(Opera.subjectLabel(o))} · ${esc(o.place)} · ${esc(o.source)}</p>
      ${o.warning?'<p class="notice-critical">'+esc(o.warning)+'</p>':''}
      ${brief?'<p class="call-brief">'+esc(brief)+'</p>':''}
      ${session?'<p class="card-meta">'+esc(session)+'</p>':''}
      <p class="opportunity-uncertainty" hidden></p>
      <details class="requirements"><summary>申请条件与材料</summary>
      ${Opera.directions(o.record||{}).filter(t=>Opera.fits(t)).map(t=>'<p class="application-track">'+esc(Opera.directionText(t))+' '+link(t.source_url,'方向说明')+(t.state==='开放报名'?link(t.application_url,'方向报名'):'')+'</p>').join('')}
      ${o.originalTitle?`<p class="opportunity-original">${esc(o.originalTitle)}</p>`:''}
      ${o.imageUrl?'<figure class="opportunity-media"><img class="opportunity-poster" src="'+esc(o.imageUrl)+'" alt="'+esc(o.imageAlt)+'" loading="lazy" decoding="async" referrerpolicy="no-referrer">'+(o.imageSourceUrl?'<figcaption>'+link(o.imageSourceUrl,'图片来源')+'</figcaption>':'')+'</figure>':''}
      <p>${esc(humanText(o.eligibility||o.summary))}</p>
      ${o.notes&&o.eligibility?'<p>'+esc(o.notes)+'</p>':''}
      <dl>${facts.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+esc(v)+'</dd></div>').join('')}</dl>
      ${Array.isArray(o.documents)?'<div class="action-row">'+o.documents.map(d=>link(d.url,d.label_zh)).join('')+'</div>':''}
      </details>
      <details class="opportunity-evidence"><summary>${sources?'公告原文':'公告出处'}</summary>
        ${contentUpdateNote}${verificationDateNote(o.verificationCheckedAt)}
        ${sources||link(o.url,o.source)}
      </details>
      <div class="action-row">${link(o.url,'查看主办方公告')}${!o.record?.confirmation_required&&!o.deadlineConflict&&o.applicationUrl!==o.url?link(o.applicationUrl,'申请入口'):''}${link(o.officialPdfUrl,'下载官方简章 PDF')}${!o.record?.confirmation_required&&window.calendarLink?.(o.title,o.deadline,o.url,"card-link",session)||""}</div></article>`;
  }).join(''):'<div class="empty">'+(callsFailed?'项目暂时无法读取，请重新加载。':'目前没有开放报名的项目。')+'</div>';
  wireCallFilters(current,showVoices);
  renderTiles();
}
function resetCalls(){
  if($('#callTabs form')){$('#callTabs form').reset();$('#callTabs form').dispatchEvent(new Event('input'));}
}
function wireCallFilters(records,showVoices){
  const host=$('#callTabs');
  if(!records.length){host.innerHTML='';return;}
  const options=[...new Set(records.filter(r=>Opera.fits(r)).map(r=>r.category))];
  const voices={soprano:'女高音',mezzo_soprano:'女中音',contralto:'女低音',countertenor:'假声男高音',tenor:'男高音',baritone:'男中音',bass:'男低音'};
  host.innerHTML=`<form class="discovery" role="search">
    <label>关键词<input id="callQuery" type="search" placeholder="${showVoices?'如 30 岁 男高音 比赛':'搜索岗位、主办方或城市'}" autocomplete="off"></label>
    <label>项目类型<select id="callType"><option value="">全部类型</option>${options.map(v=>'<option>'+esc(v)+'</option>').join('')}</select></label>
    ${showVoices?`<label>声部<select id="callVoice"><option value="">全部声部</option>${Object.entries(voices).map(([v,n])=>'<option value="'+v+'">'+n+'</option>').join('')}</select></label>`:''}
    <button class="plain" id="resetCalls" type="button">清除筛选</button>
    </form><p id="callResult" class="quiet" role="status"></p>`;
  const form=host.querySelector('form');
  const cards=$$('#opportunities .opportunity-card');
  function filter(){
    const subject=Opera.subjectQuery($('#callQuery').value);
    const intent=parseOpportunityIntent(subject.text);
    const voice=showVoices&&($('#callVoice').value||intent.voice);
    const type=$('#callType').value;
    let count=0;
    records.forEach((o,i)=>{
      const unknown=!o.voiceTypes?.length||o.voiceTypes.includes('unspecified');
      const types=type?o.category===type:!intent.type||o.type===intent.type||(intent.type==='vocal_competition'&&o.type==='music_competition')||(intent.type==='academy'&&(o.type==='young_artist'||o.school))||(intent.type==='opera_role'&&(o.type==='choir'||o.eventLabel==='试镜日期'));
      const text=normalizeSearch([Opera.funding(o.record),Opera.subjectLabel(o),...(o.record?.tracks||[]).filter(t=>Opera.fits(t)).map(t=>t.role),o.title,o.originalTitle,o.feeLabel,o.ageLabel,o.summary,o.place,o.placeAliases,o.record?.role,Opera.translated(o.place),o.source,o.category].join(' ')).replace(/italy/g,'italia');
      const match=Opera.fits(o)&&Opera.fits(o,subject.id)&&types&&(!voice||Opera.fits(o,'vocal')&&(unknown||o.voiceTypes.includes('all_voices')||o.voiceTypes.includes(voice)))
        &&ageMatchesOpportunity(intent.age,o)&&(!intent.free||o.feeEur===0)
        &&intent.terms.split(' ').every(t=>text.includes(t));
      const missing=[voice&&unknown?'声部':'',intent.age&&(o.ageMin==null||o.ageMax==null)?'年龄':''].filter(Boolean);
      cards[i].hidden=!match;
      const warning=cards[i].querySelector('.opportunity-uncertainty');
      warning.hidden=!missing.length;
      warning.textContent=missing.length?'请查看简章中的'+missing.join('、')+'要求。':'';
      if(match)count++;
    });
    const tags=[voice?voices[voice]:'',intent.free?'免费':'',intent.age?intent.age.min+(intent.age.max!==intent.age.min?'–'+intent.age.max:'')+' 岁':''].filter(Boolean);
    $('#callResult').textContent=!count&&intent.free?'没有找到注明免报名费的项目。':count?['共 '+count+' 项',...tags].join(' · '):'没找到合适的项目，试试清除筛选。';
  }
  form.addEventListener('input',filter);
  form.addEventListener('change',filter);
  form.addEventListener('submit',e=>{e.preventDefault();filter();});
  $('#resetCalls').addEventListener('click',()=>{Opera.selectSubject('');resetCalls();$('#callQuery').focus();});
  filter();
}

/* ---------- conservatories ---------- */
function fileLabel(url){
  try{
    const raw=decodeURIComponent((url.split('/').pop()||'').split('?')[0]);
    const clean=raw.replace(/\.pdf$/i,'').replace(/[_+]+/g,' ').replace(/\s+/g,' ').trim();
    if(!clean)return 'PDF';
    return clean.length>52?clean.slice(0,52)+'…':clean;
  }catch(error){return 'PDF';}
}
function staleMark(text){
  return isExpiredAcademicSnippet(text)?'<span class="cons-stale">往年公告，仅供参考</span>':'';
}
function isExpiredAcademicSnippet(text){
  const value=String(text||'');
  const currentYear=currentRomeYear();
  if(/目前|尚未|未找到|未公布|暂无|没有新一季|新一轮招生信息尚未/i.test(value))return false;
  const {ends,years}=academicYears(value);
  if(!ends.length&&!years.length)return false;
  if(/\bno new 20\d\d intake has been announced\b/i.test(value)&&Math.max(...years)>=currentYear-1)return false;
  // A programme can span New Year. Its old deadlines do not carry over.
  if(years.length&&Math.max(...years)<currentYear)return true;
  if(ends.length)return Math.max(...ends)<academicDisplayYear();
  return years.some(year=>year<currentYear)&&/ammission|admission|bando|selezione|iscrizion|audizion|报名|截止|试镜|试唱|考试|招募/i.test(value);
}
function academicDisplayYear(){
  // AFAM study-year context for excerpts and files only. Opening dates use schoolDeadline.
  const today=romeTodayDate();
  return Number(today.slice(0,4))+(Number(today.slice(5,7))>=11?1:0);
}
function academicYears(value){
  const ends=[];
  const rest=value.replace(/(?<!\d)(20\d{2})\s*[-–—/_]\s*(20\d{2}|\d{2})(?!\d)/g,(whole,start,suffix)=>{
    const end=Number(suffix.length===2?'20'+suffix:suffix);
    // Do not interpret ISO dates, years followed by a month or document IDs as programmes.
    if(end<=Number(start)||end-Number(start)>6)return whole;
    ends.push(end);
    return ' ';
  });
  return {ends,years:(rest.match(/(?<!\d)20\d{2}(?!\d)/g)||[]).map(Number)};
}
function visibleCurrentLines(lines){
  return (lines||[]).filter(line=>!isExpiredAcademicSnippet(line));
}
function currentDocs(list){
  return (list||[]).filter(url=>{
    const {ends,years}=academicYears(String(url));
    // An academic year in the filename takes precedence over the upload folder.
    if(ends.length)return Math.max(...ends)>=academicDisplayYear();
    return !years.length||Math.max(...years)>=2026 && Math.max(...years)>=currentRomeYear();
  });
}
function pickDocs(list){
  const items=currentDocs(list).filter(url=>Opera.safeLink(url)&&!/guida-dsa|dsa|accessibilit|english|inglese/i.test(url))
    .map(url=>({url,rank:/bando|ammission|iscrizion/i.test(url)?2:(/calendario|programma|prova|gradando|graduatori/i.test(url)?1:0)}))
    .sort((a,b)=>b.rank-a.rank||a.url.length-b.url.length);
  const top=items.filter(x=>x.rank===2);
  return (top.length?top.slice(0,2):items.slice(0,3)).map(x=>x.url);
}
function localPdfs(c){
  const paths=[c.pdf_local,...(c.pdf_locals||[])];
  const list=[...new Set(paths.filter(path=>/^data\/pdfs\/[a-zA-Z0-9._-]+$/.test(path)))];
  return currentDocs(list);
}
function stateLabel(state){
  const map={
    '有窗口':'已公布报名日期','只有要求':'仅有申请条件','只有大纲':'仅有考试大纲',
    '非招生页':'非招生信息','读不到':'暂无法读取','可读':'页面可正常读取',
    '报名中':'开放报名','已截止':'报名已截止','未公布':'尚未公布',
    '上期已截止':'上一期已截止','有日期':'已公布考试日期','待核实':'日期见官网','日期待核实':'日期见官网',
    '只有课程':'仅有课程介绍','有安排':'已公布考试安排','只有规则':'仅有注册规则',
    '有公告':'已发布招生公告','旧公告':'仅有往年公告'
  };
  return map[state]||state;
}
function stateClass(state=''){
  if(/报名中|开放报名/.test(state))return 'state--open';
  if(/已截止|上期已截止|上一期已截止|旧公告/.test(state))return 'state--closed';
  if(/读不到|暂无法读取/.test(state))return 'state--offline';
  return 'state--neutral';
}
function schoolDeadline(c){
  const n=manualNotes[c.number];
  if(!n||n.status!=='open'||!Opera.safeLink(n.source_url))return '';
  const end=n.application_deadline_date||isoFromText((n.deadline_lines||[]).join(' '));
  if(n.application_open_date&&(!Opera.validDate(n.application_open_date)||n.application_open_date>romeTodayDate()))return '';
  return Opera.validDate(end)?end:'';
}
function schoolState(c){
  const deadline=schoolDeadline(c);
  if(c.manual_status==='closed'||deadline&&deadline<romeTodayDate())return '已截止';
  if(c.manual_status==='open'&&deadline)return '报名中';
  return c.zh?.state||'日期待核实';
}
function academicDates(c){
  const zh=c.zh||{};
  function date(explicit,original,translated){
    return currentOrFutureAcademicDate(explicit)||
      currentOrFutureAcademicDate(isoFromText(visibleCurrentLines(original).join(' ')))||
      currentOrFutureAcademicDate(zhIsoFromText(visibleCurrentLines(translated).join(' ')));
  }
  return {deadline:date(zh.deadline_iso,c.deadline_lines,zh.d),exam:date(zh.exam_iso,c.exam_dates,zh.x)};
}
function consLine(c){
  const zh=c.zh||{};
  const zhDeadlines=visibleCurrentLines(zh.d);
  const zhExamDates=visibleCurrentLines(zh.x);
  const zhRequirements=visibleCurrentLines(zh.r);
  const {deadline:dl,exam:ex}=academicDates(c);
  const bits=[];
  if(dl)bits.push(`报名截止：${zhDate(dl)}${daysUntil(dl)<0?'（已截止）':countdown(dl).replace(/^ · /,'（') + '）'}`);
  if(ex)bits.push(`考试日期：${zhDate(ex)}`);
  if(bits.length)return bits.join(' · ');
  if(zhDeadlines.length)return humanText(zhDeadlines[0]).slice(0,60);
  if(zhExamDates.length)return humanText(zhExamDates[0]).slice(0,60);
  if(zhRequirements.length)return humanText(zhRequirements[0]).slice(0,60);
  return c.status==='ok'?'本学年的日期请看学校官网。':'官网暂时打不开，请稍后再试。';
}
function programLevel(program){
  if(program.title.includes('本科'))return 'triennio';
  if(program.title.includes('硕士'))return 'biennio';
  return '';
}
function visiblePrograms(c,level){
  return (c.programs||[]).filter(p=>Opera.fits(p)&&(level==='all'||level===programLevel(p))&&Opera.safeLink(p.source_url));
}
function consCard(c){
  const courses=visiblePrograms(c,consLevelFilter);
  const specific=courses.length&&!Opera.fits(c);
  const zh=c.zh||{};
  const state=specific?'已开设':schoolState(c);
  const sourceNotice=c.cached&&c.checked_at
    ? '上次读取于 '+formatVerificationDate(c.checked_at)+'，最新安排请以院校官网为准。'
    : c.status==='access_challenge'?'暂未读到最新公告，请直接查看院校官网。':'';
  const zhNoteLines=Array.isArray(zh.notes)?zh.notes:(zh.notes?[zh.notes]:[]);
  const rawLines=[...(c.deadline_lines||[]),...(c.exam_dates||[]),...(c.requirements||[]),...(c.fallback_lines||[]),...(zh.d||[]),...(zh.x||[]),...(zh.r||[]),...zhNoteLines];
  const hasHiddenHistory=rawLines.some(isExpiredAcademicSnippet);
  const deadlines=visibleCurrentLines(c.deadline_lines).slice(0,2);
  const dates=visibleCurrentLines(c.exam_dates).slice(0,2);
  const reqs=visibleCurrentLines(c.requirements).slice(0,2);
  const zhDeadlines=visibleCurrentLines(zh.d);
  const zhExamDates=visibleCurrentLines(zh.x);
  const zhRequirements=visibleCurrentLines(zh.r);
  const zhNotes=visibleCurrentLines(zhNoteLines);
  const said=[...deadlines,...dates,...reqs].join(' ');
  const soft=visibleCurrentLines(c.fallback_lines).filter(line=>!/[\u3400-\u9fff]/.test(line)&&!said.includes(line.slice(0,40))).slice(0,2);
  const docs=pickDocs(c.documents);
  const locals=localPdfs(c);
  const zhBlocks=[
    zhDeadlines.length?`<p><span class="zh-key">报名安排</span>${zhDeadlines.map(v=>esc(humanText(v))).join('<br>')}</p>`:'',
    zhExamDates.length?`<p><span class="zh-key">考试安排</span>${zhExamDates.map(v=>esc(humanText(v))).join('<br>')}</p>`:'',
    zhRequirements.length?`<p><span class="zh-key">申请条件</span>${zhRequirements.map(v=>esc(humanText(v))).join('<br>')}</p>`:'',
    zhNotes.length?`<p><span class="zh-key">补充说明</span>${zhNotes.map(v=>esc(humanText(v))).join('<br>')}</p>`:'',
    hasHiddenHistory?`<p><span class="zh-key">历史信息</span>往年简章不在这里列出。</p>`:''
  ].filter(Boolean).join('');
  const origBlocks=[
    deadlines.length?`<span class="orig-key">官方页面摘录 · 报名期限</span>${deadlines.map(v=>esc(publicExcerpt(v))).join('<br>')}`:'',
    dates.length?`<span class="orig-key">官方页面摘录 · 考试日期</span>${dates.map(v=>esc(publicExcerpt(v))).join('<br>')}`:'',
    reqs.length?`<span class="orig-key">官方页面摘录 · 申请要求</span>${reqs.map(v=>esc(publicExcerpt(v))).join('<br>')}`:'',
    soft.length?`<span class="orig-key">官网页面其他信息</span>${soft.map(v=>esc(publicExcerpt(v))).join('<br>')}`:''
  ].filter(Boolean).join('<br><br>');
  return `<details id="record-school:${esc(c.number)}" class="cons-card${c.number>=300?' cons-card--academy':''}">
   <summary>
     <span class="cons-city">${esc(publicExcerpt(c.city))}</span>
     <span class="cons-school">${esc(publicExcerpt(c.school))}</span>
     <span class="cons-state ${stateClass(state)}">${esc(stateLabel(state))}</span>
     <span class="cons-line">${esc(specific?courses.map(p=>p.title.split('（')[0]).join('、'):consLine(c))}</span>
     <span class="cons-caret" aria-hidden="true">›</span>
   </summary>
   <div class="cons-body">
     ${courses.length?'<div class="program-links"><strong>已核实开设的专业</strong> · 报名与考试时间请另查招生简章。'+courses.map(p=>'<a class="doc-link" href="'+esc(p.source_url)+'" target="_blank" rel="noopener">'+esc(p.title)+' ↗</a>').join('')+'</div>':''}
     ${sourceNotice?'<p class="opportunity-updated">'+esc(sourceNotice)+'</p>':''}
     ${Opera.saveButton('school:'+c.number)}
     ${state==='报名中'&&Opera.safeLink(manualNotes[c.number]?.application_url)?'<a class="doc-link" target="_blank" rel="noopener noreferrer" href="'+esc(manualNotes[c.number].application_url)+'">官方报名表 ↗</a>':''}
     ${zhBlocks&&!specific?`<div class="cons-zh">${zhBlocks}</div>`:''}
     ${state==='报名中'?'<p><a href="#open-calls/'+encodeURIComponent('school:'+c.number)+'" class="doc-link">报名详情与日历</a></p>':''}
     ${origBlocks||manualNotes[c.number]?.checked_at||c.last_verified_at?`<details class="cons-orig-wrap"><summary>${specific?"院校公告原文（未确认适用于该方向）":"招生公告原文"}</summary><div class="cons-orig">${verificationDateNote(manualNotes[c.number]?.checked_at||c.last_verified_at)}${origBlocks}${staleMark(said)}</div></details>`:''}
     ${locals.length||docs.length?'<p class="cons-docs"><span class="docs-key">对应官方文件</span>':'<p class="cons-docs">'}
       ${locals.map((u,i)=>`<a class="doc-link doc-link--local" href="${esc(u)}" target="_blank" rel="noopener">站内文件 ${locals.length>1?i+1:''}</a>`).join('')}
       ${docs.map(d=>`<a class="doc-link" href="${esc(d)}" target="_blank" rel="noopener">${esc(fileLabel(d))}</a>`).join('')}
       <a class="doc-link" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">招生与报名入口（院校官网）↗</a>
       </p>
   </div>
 </details>`;
}
function filterInstitutionRecords(records,query,dateOnly,levelFilter='all',audienceFilter='all'){
  const q=normalizeSearch(query);
  return records.filter(c=>{
    const zh=c.zh||{};
    const matching=visiblePrograms(c,levelFilter);
    if(!Opera.fits(c)){
      // Course catalogues prove availability, never a current exam, audience or application window.
      if(!matching.length||dateOnly||audienceFilter!=="all")return false;
      const fields=[c.city,Opera.cityNames(c.city),c.school,...matching.map(p=>p.title+" "+programLevel(p))];
      return !q||normalizeSearch(fields.join(" ")).includes(q);
    }
    const searchable=[...matching.map(p=>p.title+" "+programLevel(p)+" "+p.source_url),c.city,Opera.cityNames(c.city),c.school,schoolState(c),...visibleCurrentLines(c.deadline_lines),...visibleCurrentLines(c.exam_dates),...visibleCurrentLines(c.requirements),...visibleCurrentLines(c.fallback_lines),...visibleCurrentLines(zh.d),...visibleCurrentLines(zh.x),...visibleCurrentLines(zh.r),...visibleCurrentLines(Array.isArray(zh.notes)?zh.notes:[zh.notes||''])].filter(Boolean).join(' ');
    if(q&&!normalizeSearch(searchable).includes(q))return false;
    const sourceText=normalizeSearch(searchable);
    const levelMatch=levelFilter==='all'||
      (levelFilter==='triennio'&&/\btriennio\b/.test(sourceText))||
      (levelFilter==='biennio'&&/\bbiennio\b/.test(sourceText))||
      (levelFilter==='propedeutico'&&/\bpropedeutic/.test(sourceText));
    if(!levelMatch)return false;
    const internationalMatch=/国际生|国际学生|studenti stranieri|studenti internazionali|international students|extra ue|non eu|non-eu|international applicants/.test(sourceText);
    if(audienceFilter==='international'&&!internationalMatch)return false;
    if(dateOnly){
      const {deadline,exam}=academicDates(c);
      if(!deadline&&!exam)return false;
    }
    return true;
  }).sort((a,b)=>{
    const rank=record=>{
      const d=academicDates(record);
      d.deadline=currentOrFutureAcademicDate(record.deadline)||d.deadline;
      if(d.exam&&d.exam>=romeTodayDate())return {group:0,date:d.exam};
      if(d.deadline&&d.deadline>=romeTodayDate())return {group:1,date:d.deadline};
      if(d.exam||d.deadline)return {group:2,date:d.exam||d.deadline};
      return {group:3,date:'9999-12-31'};
    };
    const ra=rank(a),rb=rank(b);
    if(ra.group!==rb.group)return ra.group-rb.group;
    if(ra.date!==rb.date)return ra.date.localeCompare(rb.date);
    return String(a.school||'').localeCompare(String(b.school||''),'zh')||
      String(a.city||'').localeCompare(String(b.city||''),'zh');
  });
}
function renderConservatori(){
  const wrap=$('#consGroups');
  if(!wrap)return;
  const schools=conservatoriData.filter(c=>(c.number||0)<300).filter(c=>Opera.fits(c)||c.programs?.some(p=>Opera.fits(p)));
  const filtered=filterInstitutionRecords(schools,consQuery,consDateOnly,consLevelFilter,consAudienceFilter);
  const groups=filtered.length?[{title:'公立音乐学院',hint:'Conservatorio',items:filtered}]:[];
  wrap.innerHTML=groups.map(g=>`<section class="cons-group"><div class="cons-group-head"><h3>${g.title}</h3><span>${g.hint} · ${g.items.length} 所</span></div><div class="cons-list">${g.items.map(consCard).join('')}</div></section>`).join('');
  const emptyBox=$('#conservatoriEmpty');
  if(emptyBox)emptyBox.innerHTML=filtered.length?'':(consDateOnly||consAudienceFilter!=='all')&&!Opera.fits({})
    ?'<div class="empty">暂未核实该方向的报名日期或招生对象。取消日期和申请人群限制，可查看已开设的课程。</div>'
    :'<div class="empty">没有找到符合条件的公立音乐学院。请更换城市或调整筛选条件。</div>';
  renderTiles();
}
function renderAcademies(){
  const wrap=$('#academyGroups');
  if(!wrap)return;
  const programs=conservatoriData.filter(c=>Opera.fits(c)&&['opera_academy','choral_school'].includes(c.institution_type));
  const filtered=filterInstitutionRecords(programs,academyQuery,academyDateOnly);
  const groups=[
    {title:'歌剧院 Accademia',hint:'Opera Academy',items:filtered.filter(c=>c.institution_type==='opera_academy')},
    {title:'剧院合唱学校',hint:'Choral School · 独立培养类别',items:filtered.filter(c=>c.institution_type==='choral_school')}
  ].filter(g=>g.items.length);
  const activeAcademies=opportunities.map(publishedOpportunity).filter(item=>item&&Opera.fits(item)&&['young_artist','academy'].includes(item.type)&&(!academyDateOnly||item.deadline))
    .filter(item=>!academyQuery||normalizeSearch([item.title,item.place,item.summary].join(' ')).includes(normalizeSearch(academyQuery)));
  const institutionHtml=groups.map(g=>'<section class="cons-group"><div class="cons-group-head"><h3>'+esc(g.title)+'</h3><span>'+esc(g.hint)+' · '+g.items.length+' 个项目</span></div><div class="cons-list">'+g.items.map(consCard).join('')+'</div></section>').join('');
  const academyHtml=activeAcademies.map(item=>'<article class="opportunity-card academy-opportunity-card"><div class="card-top"><span class="badge">歌剧研修</span><span class="deadline">'+(item.title.includes('早申')?'早申截止：':'报名截止：')+esc(item.deadline?Opera.label(item.deadline)+countdown(Opera.day(item.deadline)):'暂未公布')+'</span></div><h3>'+esc(item.title)+'</h3>'+Opera.saveButton(item.id)+(item.originalTitle?'<p class="opportunity-original">'+esc(item.originalTitle)+'</p>':'')+'<p>'+esc(humanText(item.eligibility))+'</p>'+(item.feeLabel?'<p>'+esc(item.feeLabel)+'</p>':'')+'<a class="card-link" href="#open-calls/'+encodeURIComponent(item.id)+'">报名条件与简章</a><div class="card-meta"><span>'+esc(item.place)+'</span><span>'+esc(item.source)+'</span></div><a class="card-link" href="'+esc(item.url)+'" target="_blank" rel="noopener noreferrer">查看主办方公告</a>'+(item.applicationUrl!==item.url&&Opera.safeLink(item.applicationUrl)?'<a class="card-link" href="'+esc(item.applicationUrl)+'" target="_blank" rel="noopener noreferrer">查看申请材料</a>':'')+(Opera.safeLink(item.officialPdfUrl)?'<a class="card-link" href="'+esc(item.officialPdfUrl)+'" target="_blank" rel="noopener noreferrer">下载官方简章 PDF</a>':'')+'</article>').join('');
  wrap.innerHTML=(academyHtml?'<section class="cons-group"><div class="cons-group-head"><h3>近期研修项目</h3><span>'+activeAcademies.length+' 个</span></div><div class="opportunity-list">'+academyHtml+'</div></section>':'')+institutionHtml;
  const total=programs.filter(c=>c.institution_type==='opera_academy').length+activeAcademies.length;
  const count=$('#academyCount');
  if(count)count.textContent=total+' 个项目';
  const emptyBox=$('#academyEmpty');
  if(emptyBox)emptyBox.innerHTML=(filtered.length||activeAcademies.length)?'':'<div class="empty">目前没有符合条件的培训项目。</div>';
  renderTiles();
}

function renderTiles(){
  if(callsReady&&coursesReady){
    if(!callsFailed&&masterclassCount!==null)Opera.importBookmarks();
    Opera.diary();
    const note=$('#diaryStatus');
    note.hidden=!callsFailed&&!schoolsFailed&&masterclassCount!==null;
  }
  if(!$('#planner').hidden)Opera.renderPlans();
}
async function loadBoard(){
  const [updates,courseUpdate]=await Promise.all([loadConservatori(),loadMasterclassCount()]);
  $('#boardSearch').dataset.ready=updates&&courseUpdate?'true':'';
  Opera.showBoardUpdate(updates ? [...updates,courseUpdate] : []);
}
async function loadMasterclassCount(){
  let updatedAt;
  try{
    const data=await Opera.get('data/masterclasses.json');
    const isCurrentOrUndated=value=>!value||(Number.isFinite(Date.parse(value))&&Date.parse(value)>=Date.now());
    const courseNotice=$('#courseDataStatus');
    courseNotice.hidden=!data.offline;
    courseNotice.textContent=data.offline?'课程更新暂时失败，以下为上次保存的课程。报名前请核对官网。':'';
    const items=data.items.filter(item=>{
      if(!Opera.trusted(item))return false;
      if(item.publication_status!=='published'||item.review_status!=='verified'||item.publisher_status!=='official')return false;
      const eventEnd=item.end_at||item.start_at;
      return !eventEnd||isCurrentOrUndated(eventEnd);
    });
    for(const [id] of Opera.catalog)if(id.startsWith('course:'))Opera.catalog.delete(id);
    for(const item of items){
      const onTime=item.application_deadline_at?Opera.upcoming(item.application_deadline_at):item.application_deadline_date>=Opera.localDay(item);
      const state=item.registration_status==='closed'?'closed':item.registration_status==='preview'||Date.parse(item.application_open_at)>Date.now()||(!item.application_deadline_at&&!item.application_deadline_date)?'preview':onTime?'open':'closed';
      Opera.course(item,state);
    }
    masterclassCount=items.length;
    if(!data.offline)updatedAt=data.updated_at;
  }catch{masterclassCount=null;}
  coursesReady=true;
  renderTiles();
  return updatedAt;
}
async function loadConservatori(){
  let updates;
  try{
    const [data,manual,zh,opportunityData]=await Promise.all([
      'data/conservatori.json','data/conservatori_manual.json','data/conservatori_zh.json','data/opportunities.json'
    ].map(file=>Opera.get(file).catch(()=>null)));
    callsFailed=!opportunityData;
    const callStatus=$('#callDataStatus');
    callStatus.hidden=!callsFailed&&!opportunityData.offline;
    callStatus.textContent=callsFailed?'招募与比赛暂时无法刷新，请稍后重试。':callStatus.hidden?'':'更新暂时失败，以下为上次保存的项目。报名前请核对官网。';
    schoolsFailed=!data||!manual||!!(data.offline||manual.offline);
    if(!schoolsFailed&&!callsFailed&&!opportunityData.offline){
      updates=[opportunityData.updated_at,manual.updated_at];
    }
    opportunities=opportunityData?.items||[];
    conservatoriData=(data?.items||[]).filter(c=>Opera.safeLink(c.url));
    manualNotes={};
    if(manual){
      const m=manual;
      internationalPrograms=(m.programs||[]).filter(p=>p.institution_id&&Opera.safeLink(p.source_url).startsWith('https://'));
      manualNotes={};
      for(const entry of m.items||[])manualNotes[entry.number]=entry;
      for(const item of conservatoriData){
        item.programs=(m.programs||[]).filter(p=>p.number===item.number);
        const note=manualNotes[item.number];
        if(note&&Opera.safeLink(note.source_url)){
          item.manual_checked_at=note.checked_at;item.manual_source=note.source_url;
          for(const field of ['deadline_lines','exam_dates','requirements'])item[field]=note[field]||[];
          item.fallback_lines=note.notes||[];
        }
        if(note&&note.zh)item.zh=Object.assign({},note.zh);
        if(note&&note.notes&&note.notes.length)item.zh=Object.assign({},item.zh||{},{notes:note.notes});
        if(note&&note.institution_type)item.institution_type=note.institution_type;
        if(note&&['open','closed','unknown'].includes(note.status))item.manual_status=note.status;
      }
    }
    if(zh){
      const z=zh;
      zhNotes=z.items||{};
      for(const item of conservatoriData){
        const note=zhNotes[String(item.number)];
        if(!note||manualNotes[item.number]?.zh)continue;
        const merged=Object.assign({},item.zh||{});
        if(note.state)merged.state=note.state;
        if(note.d&&note.d.length)merged.d=note.d;
        if(note.x&&note.x.length)merged.x=note.x;
        if(note.r&&note.r.length)merged.r=note.r;
        item.zh=merged;
      }
    }
    const updateEl=$('#updatedAt');
    const contentUpdatedAt=data?data.content_updated_at||'':'';
    if(updateEl){
      if(contentUpdatedAt&&Number.isFinite(Date.parse(contentUpdatedAt))){
        updateEl.textContent=`院校最近更新：${new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',year:'numeric',month:'numeric',day:'numeric'}).format(new Date(contentUpdatedAt))}`;
      }else if(data?.generated_at&&Number.isFinite(Date.parse(data.generated_at))){
        updateEl.textContent='本站数据最近更新：'+new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',year:'numeric',month:'numeric',day:'numeric'}).format(new Date(data.generated_at))+' · 非院校公告发布日期';
      }else{
        updateEl.textContent='院校官网未统一注明内容更新时间；数据读取时间不是公告更新时间。';
      }
    }
  }catch(error){schoolsFailed=true;conservatoriData=[];}
  for(const [id] of Opera.catalog)if(id.startsWith('school:'))Opera.catalog.delete(id);
  for(const c of conservatoriData){
    const academy=c.number>=300;
    Opera.add({id:'school:'+c.number,title:c.city+' · '+c.school,url:c.url,kind:academy?'歌剧院培训':'院校招生',
      path:'#'+(academy?'opera-academies':'conservatori')+'/school:'+c.number,state:c.manual_status==='closed'?'closed':''});
  }
  indexDirectory();
  if(europeInstitutions.length)renderEuropeInstitutions();
  callsReady=true;
  renderCalls();
  renderConservatori();
  renderAcademies();
  if(schoolsFailed)$('#updatedAt').textContent='部分院校资料未能更新，请稍后重试。';
  if(location.hash.includes('/')&&!location.hash.startsWith('#music-library/'))route();
  return schoolsFailed ? null : updates;
}


/* ---------- European institution discovery index ---------- */
const europeCountryNames={
  Armenia:"亚美尼亚",Austria:"奥地利",Belarus:"白俄罗斯",Belgium:"比利时",
  "Bosnia and Herzegovina":"波黑",Bulgaria:"保加利亚",Croatia:"克罗地亚",Cyprus:"塞浦路斯",
  "Czech Republic":"捷克",Denmark:"丹麦",Estonia:"爱沙尼亚",Finland:"芬兰",France:"法国",
  Georgia:"格鲁吉亚",Germany:"德国",Greece:"希腊",Hungary:"匈牙利",Iceland:"冰岛",Ireland:"爱尔兰",
  Italy:"意大利",Latvia:"拉脱维亚",Lithuania:"立陶宛",Luxembourg:"卢森堡","Moldova, Republic of":"摩尔多瓦",
  Montenegro:"黑山",Netherlands:"荷兰",Norway:"挪威",Poland:"波兰",Portugal:"葡萄牙",Romania:"罗马尼亚",
  "Russian Federation":"俄罗斯",Serbia:"塞尔维亚",Slovakia:"斯洛伐克",Slovenia:"斯洛文尼亚",Spain:"西班牙",
  Sweden:"瑞典",Switzerland:"瑞士",Turkey:"土耳其",Ukraine:"乌克兰","United Kingdom":"英国"
};
function safeExternalUrl(value){
  try{const url=new URL(String(value||""));return ["https:","http:"].includes(url.protocol)?url.href:"";}catch{return "";}
}
function europeSearchText(item){
  return Opera.canon([item.institution,item.city,Opera.cityNames(item.city),item.country,
    europeCountryNames[item.country],'院校','音乐学院'].join(' '));
}
function indexDirectory(){
  const local=conservatoriData.map(c=>({
    programs:(c.programs||[]).filter(p=>Opera.safeLink(p.source_url)),
    label:c.number>=300?'意大利 · 剧院培训':'意大利 · 招生简章',
    title:c.city+' · '+c.school,
    path:'#'+(c.number>=300?'opera-academies':'conservatori')+'/school:'+c.number,
    search:Opera.canon(['意大利 Italia Italy 院校',c.number>=300?'剧院培训':'音乐学院 招生',
      c.city,Opera.cityNames(c.city),c.school].join(' '))
  }));
  const members=europeInstitutions.map(item=>({
    programs:internationalPrograms.filter(p=>p.institution_id===item.id),
    label:[europeCountryNames[item.country]||item.country,item.city,'AEC 档案'].filter(Boolean).join(' · '),
    title:item.institution,path:'#conservatori/europe:'+item.id,search:europeSearchText(item)
  }));
  Opera.setDirectory([...local,...members]);
}
function renderEuropeInstitutions(){
  const target=$("#europeInstitutions");
  if(!target)return;
  const query=Opera.canon(europeQuery);
  const subject=Opera.subjectQuery(query);
  const terms=Opera.termsFor(subject.text);
  const filtered=europeInstitutions.filter(item=>{
    const countryMatch=europeCountry==="all"||item.country===europeCountry;
    if(!countryMatch||!query)return countryMatch;
    return Opera.directoryMatches([{search:europeSearchText(item),programs:internationalPrograms.filter(p=>p.institution_id===item.id)}],terms,subject.id,'').length>0;
  }).sort((a,b)=>String(a.country).localeCompare(String(b.country))||String(a.institution).localeCompare(String(b.institution)));
  const count=$("#europeCount");
  if(count)count.textContent=filtered.length+" / "+europeInstitutions.length+" 所候选院校";
  if(!filtered.length){
    target.innerHTML='<div class="empty">没有找到匹配的院校。请调整关键词或国家筛选。</div>';
    return;
  }
  const countries=[...new Set(filtered.map(item=>item.country))];
  target.innerHTML=countries.map(country=>{
    const items=filtered.filter(item=>item.country===country);
    const cards=items.map(item=>{
      const website=safeExternalUrl(item.official_website);
      const profile=safeExternalUrl(item.aec_profile_url);
      const membership=item.aec_membership==="active_members"?"AEC 正式成员":item.aec_membership==="associate_members"?"AEC 副成员":"AEC 成员";
      const status=item.official_website?"目录已列出官网":item.profile_fetch_status==="no_official_website_listed"?"AEC 档案未列官网":item.profile_fetch_status==="fetch_error"?"AEC 档案读取失败":"AEC 档案待读取";
      return '<article id="record-europe:'+esc(item.id)+'" class="europe-institution-card">'+
        '<div class="europe-institution-meta"><span>'+esc(membership)+'</span><span>'+esc(status)+'</span></div>'+
        '<h4>'+esc(item.institution||"未命名机构")+'</h4>'+
        '<p>'+esc(europeCountryNames[item.country]||item.country)+(item.city?" · "+esc(item.city):"")+'</p>'+
        internationalPrograms.filter(p=>p.institution_id===item.id).map(p=>'<div class="program-links"><a class="doc-link" href="'+esc(p.source_url)+'" target="_blank" rel="noopener noreferrer">'+esc(p.title)+' ↗</a><p>'+esc(Opera.programStatus(p))+'</p></div>').join('')+
        '<div class="europe-institution-links">'+
        (website?'<a href="'+esc(website)+'" target="_blank" rel="noopener noreferrer">院校官网</a>':"")+
        (profile?'<a href="'+esc(profile)+'" target="_blank" rel="noopener noreferrer">AEC 档案</a>':"")+
        '</div></article>';
    }).join("");
    return '<details class="europe-country-group" '+(query||europeCountry!=="all"?"open":"")+'><summary><span>'+
      esc(europeCountryNames[country]||country)+'</span><small>'+items.length+' 所</small></summary>'+
      '<div class="europe-institution-grid">'+cards+'</div></details>';
  }).join("");
}
async function loadEuropeInstitutions(){
  const target=$("#europeInstitutions");
  try{
    const data=await Opera.get("data/europe_institutions.json");
    europeInstitutions=Array.isArray(data.items)?data.items:[];
    if(!data.offline&&europeInstitutions.length)$('#boardSearch').dataset.directory='true';
    const countries=[...new Set(europeInstitutions.map(item=>item.country).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
    const select=$("#europeCountryFilter");
    if(select)select.innerHTML='<option value="all">全部国家</option>'+countries.map(country=>'<option value="'+esc(country)+'">'+esc(europeCountryNames[country]||country)+'</option>').join("");
    const websites=europeInstitutions.filter(item=>safeExternalUrl(item.official_website)).length;
    const webCount=$("#europeWebCount");
    if(webCount)webCount.textContent=websites+" 所已从 AEC 档案找到官网入口";
    indexDirectory();
    if(location.hash.startsWith('#conservatori/europe:'))route();
    else renderEuropeInstitutions();
  }catch(error){
    if(target)target.innerHTML='<div class="empty">欧洲院校目录暂时无法载入，请稍后刷新。</div>';
    const count=$("#europeCount");if(count)count.textContent="目录暂不可用";
  }
}

/* ---------- wiring ---------- */
function bindPanelLinks(){
  document.addEventListener('click',event=>{
    if(event.defaultPrevented||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey||event.button>0)return;
    const button=event.target.closest('button.tile[data-open]');
    if(button){visit('#'+button.dataset.open);return;}
    const link=event.target.closest('a[href^="#"]');
    if(link&&(link.hash==="#share-call"||panelNames.includes(link.hash.slice(1).split('/')[0])||link.closest('.admission-links'))){
      event.preventDefault();visit(link.hash);return;
    }
    if(event.target.closest('[data-back],.mast a[href="./"]')){
      event.preventDefault();visit('');
    }
  });
}
bindPanelLinks();
$('#refreshButton').addEventListener('click',async event=>{
  const button=event.currentTarget;
  button.textContent='更新中…';button.disabled=true;
  await loadBoard();
  button.textContent='更新数据';button.disabled=false;
});
const europeInput=$('#europeSearchInput');
if(europeInput)europeInput.addEventListener('input',event=>{europeQuery=event.target.value;renderEuropeInstitutions();});
const europeSelect=$('#europeCountryFilter');
if(europeSelect)europeSelect.addEventListener('change',event=>{europeCountry=event.target.value;renderEuropeInstitutions();});
const consInput=$('#consSearchInput');
if(consInput)consInput.addEventListener('input',event=>{consQuery=event.target.value;renderConservatori();});
const academyInput=$('#academySearchInput');
if(academyInput)academyInput.addEventListener('input',event=>{academyQuery=event.target.value;renderAcademies();});
const academyToggle=$('#academyDateOnly');
if(academyToggle)academyToggle.addEventListener('click',()=>{academyDateOnly=!academyDateOnly;academyToggle.setAttribute('aria-pressed',String(academyDateOnly));renderAcademies();});
const academyExpand=$('#academyExpandAll');
if(academyExpand)academyExpand.addEventListener('click',()=>{
  const on=academyExpand.getAttribute('aria-pressed')!=='true';
  academyExpand.setAttribute('aria-pressed',String(on));
  academyExpand.textContent=on?'收起全部项目':'展开全部项目';
  $('#academyGroups .cons-card').forEach(card=>{card.open=on;});
});
const consLevel=$('#consLevelFilter');
if(consLevel)consLevel.addEventListener('change',event=>{consLevelFilter=event.target.value;renderConservatori();});
const consAudience=$('#consAudienceFilter');
if(consAudience)consAudience.addEventListener('change',event=>{consAudienceFilter=event.target.value;renderConservatori();});
const consToggle=$('#consDateOnly');
if(consToggle)consToggle.addEventListener('click',()=>{consDateOnly=!consDateOnly;consToggle.setAttribute('aria-pressed',String(consDateOnly));renderConservatori();});
const expandAll=$('#consExpandAll');
if(expandAll)expandAll.addEventListener('click',()=>{
  const on=expandAll.getAttribute('aria-pressed')!=='true';
  expandAll.setAttribute('aria-pressed',String(on));
  expandAll.textContent=on?'收起全部院校':'展开全部院校';
  $$('.cons-card').forEach(card=>{card.open=on;});
});
window.addEventListener('beforeinstallprompt',event=>{event.preventDefault();installPrompt=event;$('#installButton').hidden=false;});
$('#installButton').addEventListener('click',async()=>{if(installPrompt){installPrompt.prompt();await installPrompt.userChoice;installPrompt=null;$('#installButton').hidden=true;}else{alert('请使用 Safari 打开本网站，点击“分享”，再选择“添加到主屏幕”。');}});
if(/iphone|ipad|ipod/i.test(navigator.userAgent)&&!window.navigator.standalone){$('#installButton').hidden=false;}
if(!document.querySelector('meta[name=opera-feed]') && 'serviceWorker' in navigator && /^https?:$/.test(location.protocol))navigator.serviceWorker.register(new URL('service-worker.js',sourceRoot)).catch(()=>{});
$('#musicSearchForm').addEventListener('submit',event=>{event.preventDefault();renderMusicSearch($('#musicSearchInput').value);});
function selectMusicCategory(value){
  musicCategory=value;
  $$('[data-music-category]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.musicCategory===value)));
  const piano=value==='piano';
  const hideVocalFilters=value==='opera'||piano;
  $('#musicSearchInput').placeholder=piano?'曲名或作曲家':'曲名、作曲家或唱词';
  for(const block of $$('#music-library .score-invite, #music-library .quick-music'))block.hidden=piano;
  $('#musicVoiceFilter').closest('label').hidden=hideVocalFilters;
  $('#musicPdfOnly').closest('label').hidden=hideVocalFilters;
  const study=$('#musicStudyOnly');
  if(study){
    study.closest('label').hidden=hideVocalFilters;
    if(hideVocalFilters)study.checked=false;
  }
  if(hideVocalFilters){$('#musicVoiceFilter').value='all';$('#musicPdfOnly').checked=false;}
}
$$('[data-music-category]').forEach(button=>button.addEventListener('click',()=>{
  selectMusicCategory(button.dataset.musicCategory);
  $('#musicSearchInput').value='';
  if(libraryFailed)ensureLibrary();
  renderMusicSearch('');
}));
$('#musicStudyOnly')?.addEventListener('change',()=>renderMusicSearch($('#musicSearchInput').value));
$('#musicPdfOnly')?.addEventListener('change',()=>renderMusicSearch($('#musicSearchInput').value));
const musicVoiceFilter=$('#musicVoiceFilter');
if(musicVoiceFilter)musicVoiceFilter.addEventListener('change',()=>renderMusicSearch($('#musicSearchInput').value));
let musicSearchTimer=null;
$('#musicSearchInput').addEventListener('input',event=>{clearTimeout(musicSearchTimer);musicSearchTimer=setTimeout(()=>renderMusicSearch($('#musicSearchInput').value),160);});
document.addEventListener('click',event=>{
  const suggest=event.target.closest('[data-suggest]');
  if(suggest){
    const value=suggest.dataset.suggest||'';
    $('#musicSearchInput').value=value;
    renderMusicSearch(value);
    focusSection($('#musicSearchForm'));
    return;
  }
  const toggle=event.target.closest('.lyrics-toggle');
  if(toggle){
    const card=toggle.closest('.music-result');
    const full=card.querySelector('.lyrics-full');
    const preview=card.querySelector('.lyrics-preview');
    const open=toggle.dataset.open==='1';
    if(full)full.hidden=open;
    if(preview)preview.hidden=!open;
    toggle.dataset.open=open?'0':'1';
    toggle.textContent=open?'展开完整文本':'收起文本';
  }
});
$$('.search-chip').forEach(button=>button.addEventListener('click',()=>{const q=button.dataset.query;if(!q)return;selectMusicCategory('all');if($('#musicStudyOnly'))$('#musicStudyOnly').checked=false;$('#musicSearchInput').value=q;renderMusicSearch(q);button.closest('details').open=false;focusSection($('#musicSearchForm'));}));
const sourcesLink=$('#sourcesLink');
if(sourcesLink)sourcesLink.addEventListener('click',event=>{const note=$('#sources-note');if(note){event.preventDefault();note.scrollIntoView({behavior:'smooth',block:'nearest'});}});
renderMusicSearch('');
renderTiles();
loadRepertoire();
loadBoard();
loadEuropeInstitutions();

if(location.hash)route();

document.addEventListener('disciplinechange',()=>{
  if(!callsReady)return;
  const form=$('#callTabs form');
  const previous=form?[...form.elements].map(el=>[el.id,el.value]):[];
  renderCalls();
  for(const [id,value] of previous)if(id&&document.getElementById(id))document.getElementById(id).value=value;
  if($('#callType')?.selectedIndex===-1)$('#callType').value='';
  $('#callTabs form')?.dispatchEvent(new Event('input'));
  renderConservatori();
  renderAcademies();
  Opera.diary();
});
