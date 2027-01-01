// One random key per submission, never a browser key. Only the aggregate survives expiry.
const day = 86400000;
const date = (offset=0) => new Date(Date.now()+offset*day).toISOString().slice(0,10);
const subjects = ['all','vocal','opera_coaching','collaborative_piano','piano'];
const kinds = ['专业需求','信息遗漏','信息错误','功能建议','使用体验','成功案例'];
const events = new Set(['distinct','new','return','d7','d30','apply','score','subscribe','pending','search-hit','search-empty','saved',
  ...subjects.map(s=>'filter_'+s), ...['home','calls','schools','courses','training','music','voice','other'].map(s=>'page_'+s)]);
const attempts = new Map();
const ttl = days=>({expirationTtl:days*86400});
const clean = (x,n=120) => typeof x==='string' && x.length<=n && !/[@<>]|https?:|(?:\d[\s()+-]*){7}|微信号|手机号|身份证/i.test(x) ? x.trim() : '';
function feedback(input){
  if(!kinds.includes(input.kind)||!subjects.includes(input.subject)||!clean(input.problem,360)) return null;
  return {kind:input.kind,subject:input.subject,problem:clean(input.problem,360)};
}
async function body(request,max){
  if(!/^application\/json\b/i.test(request.headers.get('Content-Type')||'') ||
    Number(request.headers.get('Content-Length'))>max || !request.body) return null;
  const reader=request.body.getReader(), decoder=new TextDecoder();
  let raw='',size=0;
  while(true){
    const {value,done}=await reader.read();
    if(done) break;
    if((size+=value.length)>max){reader.cancel();return null;}
    raw+=decoder.decode(value,{stream:true});
  }
  try{return JSON.parse(raw+decoder.decode());}catch{return null;}
}
async function intake(request,kv,path,{PUBLIC_SITES,corsJson,json}){
  const origin=request.headers.get('Origin');
  if(!PUBLIC_SITES.has(origin))return json({error:'origin'},403);
  const reply=(status=200)=>corsJson({ok:status===200},status,origin);
  if(request.method==='OPTIONS')return reply();
  if(request.method!=='POST')return reply(405);
  const event=path==='event',ip=request.headers.get('CF-Connecting-IP')||'unknown';
  const windowKey=path+':'+ip, now=Date.now();
  if(attempts.size>4000) for(const [k,v] of attempts) if(v.until<now) attempts.delete(k);
  let rate=attempts.get(windowKey);
  if(!rate||rate.until<now)rate={until:now+600000,n:0};
  if(attempts.size>5000 || ++rate.n>(event?45:5))return reply(429);
  attempts.set(windowKey,rate);
  const x=await body(request,event?300:2000);
  if(x?.consent!==true||x.hp)return reply(400);
  const id=crypto.randomUUID();
  if(event){
    if(!events.has(x.event)||request.headers.get('Sec-GPC')==='1'||request.headers.get('DNT')==='1')return reply(400);
    await kv.put('measure:'+date()+':'+x.event+':'+id,'1',ttl(45));
  }else{
    const row=feedback(x);
    if(!row)return reply(400);
    await kv.put('need:'+id,JSON.stringify({...row,source:'网站',status:'待评估',created:date()}),ttl(30));
  }
  return reply();
}
async function list(kv,prefix,limit=1000,pages=1){
  const names=[];
  let cursor;
  do{
    const page=await kv.list({prefix,limit,cursor});
    names.push(...page.keys.map(k=>k.name));
    if(page.list_complete)return {names,complete:true};
    cursor=page.cursor;
  }while(--pages>0);
  return {names,complete:false};
}
async function records(kv,prefix,limit){
  const {names,complete}=await list(kv,prefix,limit);
  const values=names.length?await kv.get(names,'json'):new Map();
  const rows=names.filter(name=>values.get(name)).map(name=>({id:name.slice(prefix.length),...values.get(name)}));
  return {rows,complete};
}
export function measures(names,complete,today){
  const counts={}, history={};
  const elapsed=(new Date(today).getUTCDay()+6)%7;
  let distinct=0;
  if(!complete)return null;
  for(const key of names){
    const [,d,e]=key.split(':');
    const age=(Date.parse(today)-Date.parse(d))/day;
    if(e==='distinct'){
      if(age>elapsed&&age<=elapsed+7)distinct++;
      continue;
    }
    if(age>=1&&age<=7)counts[e]=(counts[e]||0)+1;
    if(e==='new')history[age]=(history[age]||0)+1;
  }
  const returns=n=>{
    let cohort=0;
    for(let i=1;i<=7;i++)cohort+=history[i+n]||0;
    const returned=counts['d'+n]||0;
    return cohort && returned<=cohort ? [returned,cohort] : null;
  };
  return {counts,distinct:distinct||null,d7:returns(7),d30:returns(30)};
}
function usage(d){
  const days=d.cloudflare?.has_events?d.cloudflare.days.filter(x=>x.date<date()):[];
  function sum(week,key){
    const window=days.filter(x=>x.date>=date(-7*(week+1))&&x.date<date(-7*week));
    return window.length===7?window.reduce((n,x)=>n+x[key],0):null;
  }
  return {visits:sum(0,'visits'),previous:sum(1,'visits'),views:sum(0,'pageviews'),
    newSubscriptions:d.buttondown?.ok?d.buttondown.new_subscribers_7d:null};
}
async function snapshot(kv,env,x,getDashboardData){
  const [previous,events,needs,partners,traffic]=await Promise.all([
    kv.get('week:'+date(-7),'json'),list(kv,'measure:',1000,7),records(kv,'need:',100),
    records(kv,'partner:',100),getDashboardData(env)]);
  const frequency={};
  for(const row of needs.rows)if(row.created>=date(-7)&&row.created<date())
    frequency[row.kind]=(frequency[row.kind]||0)+1;
  const previousIDs=previous&&new Set(previous.ids);
  const active=x.ids.filter(id=>!previousIDs?.has(id));
  if(previousIDs&&x.highlights){
    const fresh=active.map(id=>x.highlights[id]).filter(Boolean);
    if(fresh.length)x.drafts['本周新增提醒']='社群 · 对照七天前新增的可申请项目，提交前请复查各方向。\n'+fresh.slice(0,5).join('\n\n');
  }
  delete x.highlights;
  const recent=partners.rows.filter(r=>r.updated>=date(-7)&&r.updated<date());
  const stats={date:date(),from:date(-7),to:date(-1),usage:usage(traffic),
    signals:measures(events.names,events.complete,date()),feedback:needs.complete?frequency:null,
    priorFeedback:previous?.feedback??null,partnerChanges:partners.complete?recent.length:null,
    added:previousIDs?active:null,priorQuality:previous?.quality??null,ids:x.ids,quality:x.quality,
    observation:x.observation,revision:x.revision,disciplines:x.disciplines};
  await kv.put('week:'+date(),JSON.stringify(stats),ttl(70));
  await kv.put('market:latest',JSON.stringify({...x,stats}),ttl(14));
}
async function edit(kv,path,request,x,json){
  const [type,id,extra]=path.split('/');
  const partner=type==='partner';
  if(!['need','partner'].includes(type)||extra!==undefined||
    (id&&!/^[a-z0-9.-]{1,120}$/.test(id))||(partner&&!id))return json({},400);
  const key=type+':'+(id||crypto.randomUUID());
  if(request.method==='DELETE'&&id){await kv.delete(key);return json({ok:true});}
  if(request.method!=='POST'||!x)return json({},400);
  const prior=id?await kv.get(key,'json'):null;
  const info=partner?{}:feedback(x);
  if(!info||(!partner&&id&&!prior)||!clean(x.status,24)||!clean(x.source,60))return json({},400);
  const row={...info,created:prior?.created||date(),updated:date()};
  for(const field of ['source','scope','cost','value','validation','status']){
    row[field]=clean(x[field],field==='source'?60:120);
    if(x[field]&&!row[field])return json({},400);
  }
  const days=partner||row.source!=='网站'?180:30;
  if(prior?.source==='网站')row.source='网站';
  await kv.put(key,JSON.stringify(row),{expiration:Date.parse(row.created)/1000+(row.source==='网站'?30:days)*86400});
  return json({ok:true});
}
export async function market(request,env,helpers){
  const {json,response,validSession,sameOrigin,getDashboardData,PAGE}=helpers;
  const url=new URL(request.url), path=url.pathname.slice('/api/market/'.length),kv=env.CONTENT_DRAFTS;
  if(['feedback','event'].includes(path))return intake(request,kv,path,helpers);
  const auth=await validSession(request,env.OPS_DASHBOARD_PASSWORD);
  if(url.pathname==='/market')return response(auth?marketPage:PAGE);
  if(!auth)return json({error:'unauthorized'},401);
  if(request.method==='GET'&&path==='report'){
    const [latest,needs,partners,history]=await Promise.all([
      kv.get('market:latest','json'),records(kv,'need:',100),records(kv,'partner:',100),list(kv,'week:',100)]);
    const archive=history.names.length?await kv.get(history.names,'json'):new Map();
    const week=history.names.map(name=>archive.get(name)).filter(Boolean);
    return json({latest,needs,partners,week});
  }
  if(!sameOrigin(request))return json({},403);
  if(path==='snapshot'&&request.method==='POST'){
    const x=await body(request,300000);
    if(!Array.isArray(x?.ids)||!Array.isArray(x.partners)||!x.quality||!x.drafts)return json({},400);
    await snapshot(kv,env,x,getDashboardData);
    return json({ok:true});
  }
  return edit(kv,path,request,request.method==='POST'?await body(request,4000):null,json);
}

const marketPage=String.raw`<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>OperaLab · 每周经营</title>
<style>
*{box-sizing:border-box}body{max-width:920px;margin:auto;padding:20px;background:#faf7f0;color:#332724;font:16px/1.65 system-ui}
section,details{margin:14px 0;padding:16px;background:white;border-radius:12px;border:1px solid #e3d6c8}
summary,a,h1,h2{color:#702337}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
input,select,textarea,button{width:100%;margin:4px 0 10px;padding:10px;font:inherit;color:inherit;background:white;border:1px solid #aa988a;border-radius:7px}
button{color:white;background:#702337;cursor:pointer}label{display:block}button+button{background:#564942}h2{font-size:20px}
</style><a href="/">← 运营首页</a><h1>每周经营</h1>
<p id="status" role="status">读取中…</p>
<section><h2>最近七个完整日 · UTC</h2><select id="asof" aria-label="选择报告日期"></select><pre id="report"></pre></section>
<section><h2>需求与访谈</h2><p>仅记录匿名问题。不要写姓名、联系方式、链接或私聊原文。网站反馈保留 30 天，内部记录保留 180 天。先验证再排期。</p><div id="needs"></div></section>
<section><h2>机构合作</h2><p>官网入口仅用于人工核对。所有文案均为草稿，不会发送。</p><select id="institution" aria-label="选择机构"></select><pre id="research"></pre><div id="work"></div><pre id="mail"></pre></section>
<section><h2>本周选题 · 发布前复查原文和时区</h2><div id="drafts"></div></section>
<script>
const $=id=>document.getElementById(id);
const unknown='尚未建立基线';
const show=x=>x??unknown;
const tally=x=>x?Object.entries(x).sort((a,b)=>b[1]-a[1]).map(([k,v])=>k+' '+v).join('，')||'0':unknown;
const rate=x=>x?x.join('/')+'（'+Math.round(100*x[0]/x[1])+'%）':unknown;
function report(s,week){
  const u=s.usage,m=s.signals,q=s.quality;
  const current=week.filter(w=>w.date<=s.date&&w.date>s.from);
  const watch=new Map(current.map(w=>[w.observation?.name,w.observation]));
  const revisions=[...new Set([...current,s].map(w=>w.revision).filter(Boolean))].join('\n');
  $('report').textContent=[
    s.from+' — '+s.to+'，内容快照 '+s.date,
    '1. 增长 · 独立用户及社群净增 '+unknown+'。上个完整自然周自愿浏览器估计 '+show(m?.distinct)+'。访问 '+show(u.visits)+'，前七日 '+show(u.previous),
    '2. 反馈 · 仍保留的需求 '+tally(s.feedback)+'。上周 '+tally(s.priorFeedback),
    '3. 使用 · 浏览量 '+show(u.views)+'，Buttondown 近七天新增 '+show(u.newSubscriptions)+'。自愿统计按浏览器每天每类一次，pending 仅为待确认。'+(m&&Object.keys(m.counts).length?tally(m.counts):unknown)+'。第 7 天留存 '+rate(m?.d7)+'，第 30 天 '+rate(m?.d30),
    '   搜索有结果 '+show(m?.counts?.['search-hit'])+'，无结果 '+show(m?.counts?.['search-empty'])+'，加入清单 '+show(m?.counts?.saved)+'。同一浏览器可同时命中多类，不能推算逐次搜索比例或报名人数。',
    '4. 公开且可申请的招募及课程 '+s.ids.length+' 项。分专业有交叉，'+tally(s.disciplines)+'。比七天前新增 '+(s.added?s.added.length+' 项 '+s.added.join('、'):unknown),
    '5. 固定样本 '+q.panel+' 条，意大利已核实目标命中 '+rate(q.coverage)+'，七天前 '+rate(s.priorQuality?.coverage)+'。日期 '+rate(q.dates)+'，专业 '+rate(q.labels)+'，未误报开放的反例 '+rate(q.negatives)+'，额外重复记录 '+show(q.duplicates)+'。'+q.note,
    '6. 竞争观察 · '+[...watch.values()].filter(Boolean).map(o=>[o.name,o.status,o.decision,o.url].join(' · ')).join('\n'),
    '7. 本周有记录变动的机构 '+show(s.partnerChanges)+'，沟通结果见机构记录',
    '8. 运行成本 · 未接入账单，实际金额未知。沿用既有日任务和 KV',
    '9. 本周产品改进 · '+(revisions||'未获得合并记录'),
    '10. 下周优先核实 '+(q.missing||'待定案例')+'；复核反馈最高频问题；检查报名点击和回访样本量'
  ].join('\n\n');
}
function el(p,tag,text){
  const x=document.createElement(tag);p.append(x);if(text!=null)x.textContent=text;return x;
}
function editor(host,row,partner=false){
  const box=el(host,'details');
  el(box,'summary',(row.created||'')+' '+(row.status||'')+' '+(partner?'合作跟进':row.problem||'录入社群需求'));
  const form=el(box,'form');
  const fields=partner?{}:{kind:'类型',subject:'专业',problem:'实际问题'};
  Object.assign(fields,{source:'来源或公开渠道',scope:'影响范围',cost:'投入上限',value:partner?'机构需求与合作价值':'预期价值',validation:'验证方式',status:'实际状态'});
  const options={kind:['专业需求','信息遗漏','信息错误','功能建议','使用体验','成功案例'],subject:['all','vocal','opera_coaching','collaborative_piano','piano']};
  for(const [key,label] of Object.entries(fields)){
    const node=el(el(form,'label',label),options[key]?'select':key==='problem'?'textarea':'input');
    for(const text of options[key]||[])el(node,'option',text);
    node.name=key;node.required=true;node.maxLength=key==='problem'?360:key==='source'?60:key==='status'?24:120;
    node.value=row[key]||options[key]?.[0]||'';
    if(key==='source'&&row.source==='网站')node.readOnly=true;
  }
  const path='/api/market/'+(partner?'partner':'need')+(row.id?'/'+row.id:'');
  async function save(method){
    const r=await fetch(path,{method,headers:{'Content-Type':'application/json'},body:method==='POST'?JSON.stringify(Object.fromEntries(new FormData(form))):undefined});
    alert(r.ok?'已保存，约一分钟后刷新确认。':'保存失败，请检查登录、长度及敏感内容。');
  }
  el(form,'button','保存');
  form.onsubmit=e=>{e.preventDefault();save('POST')};
  if(row.created){const del=el(form,'button','删除记录');del.type='button';del.onclick=()=>{if(confirm('确认删除这条记录？'))save('DELETE')}}
}
fetch('/api/market/report').then(r=>r.json()).then(({latest,needs,partners,week})=>{
  $('status').textContent=(needs.complete&&partners.complete?'':'列表超过展示上限，计数可能不完整。')+(latest?'请勿公开本页数据。':'等待日任务首次上传。');
  editor($('needs'),{source:'社群访谈',status:'待评估'});
  for(const row of needs.rows)editor($('needs'),row);
  if(!latest)return;
  const archive=new Map([...week,latest.stats].map(s=>[s.date,s]));
  for(const key of [...archive.keys()].sort().reverse())el($('asof'),'option',key);
  $('asof').onchange=()=>report(archive.get($('asof').value),week);
  $('asof').value=latest.stats.date;
  $('asof').onchange();
  for(const [title,copy] of Object.entries(latest.drafts)){
    const d=el($('drafts'),'details');el(d,'summary',title);el(d,'pre',copy);
  }
  const select=$('institution');
  for(const o of latest.partners)el(select,'option',o.name+' · '+o.id).value=o.id;
  select.onchange=()=>{
    const org=latest.partners.find(o=>o.id===select.value);if(!org)return;
    $('research').textContent=[org.category,org.url,org.contact,org.value,org.history].join('\n');
    $('work').replaceChildren();
    editor($('work'),partners.rows.find(o=>o.id===org.id)||{id:org.id,source:'机构官网',value:org.value,status:'暂无沟通记录'},true);
    $('mail').textContent=org.proposal+'\n\n'+org.mail;
  };
  select.onchange();
}).catch(()=>$('status').textContent='读取失败，请重新登录。');
</script></html>`;
