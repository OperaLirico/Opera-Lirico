/* Shared, browser-local application list. No personal data in feed requests. */
window.Opera = (() => {
  'use strict';
  const $ = sel => document.querySelector(sel);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const key = 'operalab.applications.v1';
  const stages = ['已收藏', '准备中', '已提交', '已结束'];
  const tasks = ['核对资格和截止时间','确认曲目与考试安排','备齐简章要求的材料','提交后保存回执'];
  const catalog = new Map();
  const cities = {Saluzzo:'萨卢佐',Lucca:'卢卡',Pesaro:'佩萨罗',Milano:'米兰',Genova:'热那亚',Spoleto:'斯波莱托',Verona:'维罗纳','Nardò':'纳尔多',
    Perugia:'佩鲁贾',Sanguinetto:'桑圭内托',Castelfiorentino:'卡斯泰尔菲奥伦蒂诺',Gorizia:'戈里齐亚',Breno:'布雷诺',Osimo:'奥西莫',Firenze:'佛罗伦萨',
    Busseto:'布塞托',Monopoli:'莫诺波利',Roma:'罗马',Torino:'都灵',Parma:'帕尔马',Italia:'意大利',Italy:'意大利'};
  const categories = {choir:'合唱团',opera_role:'试镜',vocal_competition:'比赛',concert_performance:'演出',
    young_artist:'培训',academy:'培训',master:'大师班',conservatory_admission:'招生'};
  const canon = val=>String(val||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
  const translated = place=>Object.entries(cities).filter(([city])=>canon(place).includes(canon(city))).map(([,name])=>name).join(' ');
  const marker = '<svg aria-hidden="true" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M5.5 4a1.5 1.5 0 0 1 1.5-1.5h10A1.5 1.5 0 0 1 18.5 4v17L12 16.8 5.5 21Z"/></svg>';
  let memory = false, saved = read(), noticeTimer;
  function read() {
    try {
      const entries = JSON.parse(localStorage.getItem(key) || '[]');
      return new Map(entries.filter(pair => Array.isArray(pair) && typeof pair[0] === 'string'
        && typeof pair[1]?.title === 'string' && Array.isArray(pair[1].checks) && stages.includes(pair[1].stage)));
    } catch { memory = true; return new Map(); }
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
      b.setAttribute('aria-label',(active?'移出清单，':'加入清单，') + (catalog.get(id)?.title || '项目'));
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
    const verified=r.last_verified_at||r.checked_at;
    if(!exact(verified)||Date.parse(verified)>Date.now()+60000)return false;
    if(!safeLink(r.source_url).startsWith('https://')||!Array.isArray(r.evidence))return false;
    const links=[r.source_url,r.announcement_url,r.official_pdf_url].filter(Boolean).map(safeLink);
    if(!r.evidence.some(e=>String(e?.excerpt||'').trim()&&exact(e.checked_at)&&Date.parse(e.checked_at)<=Date.now()+60000&&
      safeLink(e.url).startsWith('https://')&&links.includes(safeLink(e.url))))return false;
    const {application_deadline_at:at,application_deadline_date:date,application_open_at:opens}=r;
    if(at&&date||date&&!validDate(date)||at&&!exact(at)||opens&&!exact(opens))return false;
    if(opens&&(at&&Date.parse(opens)>Date.parse(at)||date&&day(opens)>date))return false;
    if([r.start_at,r.end_at,r.audition_start_at,r.audition_end_at].some(x=>x&&!exact(x)))return false;
    if(r.start_at&&r.end_at&&Date.parse(r.start_at)>Date.parse(r.end_at))return false;
    return true;
  }
  async function get(file) {
    const url = new URL(file,location.href);
    if(url.origin !== location.origin || !url.pathname.includes('/data/')) throw Error('Invalid collection');
    const name = url.pathname.split('/').pop();
    async function readJSON(target) {
      const ctl = new AbortController();
      const timeout = setTimeout(() => ctl.abort(),15000);
      try {
        const response = await fetch(target,{cache:'no-store',signal:ctl.signal,credentials:'same-origin',referrerPolicy:'no-referrer'});
        if(!response.ok) throw Error('HTTP '+response.status);
        const data = await response.json();
        if (!data.items || (name !== 'conservatori_zh.json' && !Array.isArray(data.items))) throw Error('Invalid collection');
        if(response.headers?.get('X-OperaLab-Cache')==='offline')data.offline=true;
        return data;
      } finally { clearTimeout(timeout); }
    }
    return readJSON(url);
  }
  const dateFormat = new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Rome',year:'numeric',month:'2-digit',day:'2-digit'});
  function day(raw = new Date()) {
    if (typeof raw === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
    return raw && Number.isFinite(+new Date(raw)) ? dateFormat.format(new Date(raw)) : '';
  }
  function upcoming(raw) {
    if(!raw) return false;
    if(/^\d{4}-\d{2}-\d{2}$/.test(raw)) return validDate(raw) && raw >= day();
    return exact(raw) && Date.parse(raw) >= Date.now();
  }
  function label(raw) {
    if(!raw || !day(raw)) return '报名截止日期暂未公布';
    const [y,m,d] = day(raw).split('-');
    const time = raw.includes('T') ? ' ' + new Intl.DateTimeFormat('zh-CN',{timeZone:'Europe/Rome',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(raw)) : '';
    return y+' 年 '+Number(m)+' 月 '+Number(d)+' 日'+time;
  }
  function add(record) {
    const group=record.kind==='歌剧院培训'?'培训':categories[record.type]||record.kind;
    const search=canon([record.title,record.originalTitle,record.teacher,record.place,translated(record.place),record.summary,record.source,record.voices?.join(" "),record.kind,group,['opera_role','choir'].includes(record.type)?'试镜 audition audizione casting':''].join(' '));
    catalog.set(record.id,{...record,group,search,url:safeLink(record.url)});
    return record.id;
  }
  function saveButton(id, compact=false) {
    const title = catalog.get(id)?.title;
    if (!title) return '';
    const active = saved.has(id);
    return '<button type="button" class="bookmark'+(compact?' compact':'')+'" data-bookmark="'+esc(id)+'" aria-label="'+esc((active?'移出清单，':'加入清单，')+title)+'" aria-pressed="'+active+'" title="'+(active?'移出清单':'加入申请清单')+'">'+marker+(compact?'':'<span>'+(active?'已收藏':'加入清单')+'</span>')+'</button>';
  }
  function course(x, state) {
    return add({id:'course:'+x.id, title:auditionText(x.title_zh||x.title), kind:'大师班',type:'master',originalTitle:x.title,teacher:x.teacher,verificationCheckedAt:x.last_verified_at||x.checked_at,feeLabel:x.fee_label_zh,summary:x.description_zh,source:x.source_name,url:x.source_url,
      path:'masterclasses.html?id='+encodeURIComponent(x.id)+'#masterList', place:x.location,
      deadline:x.application_deadline_at||x.application_deadline_date||'',state});
  }
  const order = (a,b) => (day(a?.deadline)||'9999').localeCompare(day(b?.deadline)||'9999') || String(a?.deadline||'').localeCompare(String(b?.deadline||''));
  const ready = record => record && record.state !== 'closed' && record.state !== 'preview' && upcoming(record.deadline);
  let month = day().slice(0,7), selected = '', more = false, group = '';
  function resetBoard(){
    selected='';group='';more=false;$('#query').value='';diary();
  }
  function diary() {
    if (!$('#diary')) return;
    const rank = r=>ready(r)?0:r.state==='closed'||r.deadline&&!upcoming(r.deadline)?3:r.state==='preview'?2:1;
    const all=[...catalog.values()].filter(r=>r.type&&rank(r)!==3).sort((a,b)=>rank(a)-rank(b)||order(a,b));
    const issue=$('#romeIssue');
    if(issue){
      issue.dateTime=day();
      issue.textContent=new Intl.DateTimeFormat('it-IT',{day:'numeric',month:'long',year:'numeric',timeZone:'Europe/Rome'}).format(new Date());
      const timed=all.filter(ready).length,preview=all.filter(r=>r.state==='preview').length;
      const unknown=all.length-timed-preview;
      $('#issueSummary').textContent=all.length?[
        timed+' 项有报名期限',preview?preview+' 门课程预告':'',unknown?unknown+' 项日期待核实':''
      ].filter(Boolean).join('，'):'目前暂无可列出的报名安排。';
      const flags=all.filter(r=>r.warning||r.deadlineConflict);
      $('#errata').hidden=!flags.length;
      $('#correctionList').innerHTML=flags.map(r=>'<a href="'+esc(r.path)+'">'+esc(r.title)+' ↗</a><p>'+esc(r.warning||r.notes||'截止日期有出入，请向主办方确认。')+'</p>').join('');
    }
    const query=canon(auditionText($('#query').value));
    const groups=['',...new Set(all.map(r=>r.group))];
    if(!groups.includes(group))group='';
    const tabs=$('#agendaTabs');
    if(tabs.children.length!==groups.length||groups.some((g,i)=>tabs.children[i]?.dataset.group!==g)){
      tabs.innerHTML=groups.map(g=>'<button type="button" data-group="'+esc(g)+'">'+esc(g||'全部')+'</button>').join('');
    }
    for(const button of tabs.children)button.setAttribute('aria-pressed',String(group===button.dataset.group));
    const matches=all.filter(e=>(!group||group===e.group)&&query.split(/\s+/).every(t=>e.search.includes(t)));
    const entries = matches.filter(ready);
    const summary=$('#filterSummary');
    summary.hidden=!query&&!group&&!selected;
    const shown = selected ? entries.filter(e => day(e.deadline) === selected) : matches;
    summary.textContent=[query?'“'+$('#query').value.trim()+'”':'',group,shown.length+' 项'].filter(Boolean).join(' · ');
    const toggle = $('#showMore');
    toggle.hidden = !selected && matches.length <= 5 && !query && !group;
    toggle.textContent = selected ? '返回近期' : query||group?'清除筛选':more ? '收起' : '查看全部';
    $('#nextTitle').textContent = selected ? Number(selected.slice(5,7))+' 月 '+Number(selected.slice(-2))+' 日' : query?'搜索结果':group||more?'近期机会':'近期截止';
    $('#nextList').innerHTML = shown.length ? shown.slice(0,more||query||group ? undefined : 5).map(e => {
      const [year,m,d] = day(e.deadline).split('-');
      const place = (e.place||'').replace(/,?\s*(Italia|Italy)$/i,'').trim();
      const when = ready(e) ? '<time datetime="'+esc(e.deadline)+'" aria-label="截止于'+esc(label(e.deadline))+'"><b>'+d+'</b><span>'+Number(m)+' 月</span><small>'+year+'</small></time>' :
        '<span class="agenda-state">'+(e.deadlineConflict?'待确认':rank(e)===3?'已截止':rank(e)===2?'预告中':'待公布')+'</span>';
      const city=Object.entries(cities).sort(([a],[b])=>place.indexOf(a)-place.indexOf(b)).find(([name])=>!['Italia','Italy'].includes(name)&&place.includes(name));
      const where=city?city[1]+' '+city[0]:place;
      const clock=ready(e)&&e.deadline.includes('T')?label(e.deadline).slice(-5)+' 截止':'';
      const fee=(e.type==='master'&&e.feeLabel?.startsWith('正式学员')?e.feeLabel.split('（')[0]:e.feeLabel)||(e.feeEur==null?'':e.feeEur===0?'免报名费':'€'+e.feeEur);
      const stale=e.verificationCheckedAt&&Date.now()-Date.parse(e.verificationCheckedAt)>604800000;
      const checked=e.verificationCheckedAt?'核对 '+day(e.verificationCheckedAt).replaceAll('-','.'):'';
      const metadata=[where,clock,fee].filter(Boolean).map(t=>'<span>'+esc(t)+'</span>').join('');

      return '<div class="agenda-row"><a href="'+esc(e.path)+'">'+when+
        '<div class="agenda-copy"><div class="byline"><span>'+esc(e.group)+'</span><span class="'+(stale?'review-late':'')+'">'+esc(checked)+(stale?' · 待复核':'')+'</span></div>'+
        '<h3>'+esc(e.title)+'</h3><div class="row-facts">'+metadata+(e.warning?'<strong>简章有出入</strong>':'')+'</div></div></a>'+saveButton(e.id,true)+'</div>';
    }).join(''):'<p class="quiet">没有找到符合条件的项目。<button class="plain" id="clearBoard" type="button">清除筛选</button></p>';
    $('#clearBoard')?.addEventListener('click',resetBoard);
    const [year,num] = month.split('-').map(Number);
    const days = new Date(Date.UTC(year,num,0)).getUTCDate();
    const start = (new Date(Date.UTC(year,num-1,1)).getUTCDay()+6)%7;
    $('#calendarMonth').textContent = year+' 年 '+num+' 月';
    let html = [...'一二三四五六日'].map(w=>'<span class="weekday">'+w+'</span>').join('') + '<span></span>'.repeat(start);
    for(let i=1;i<=days;i++) {
      const date = month+'-'+String(i).padStart(2,'0');
      const count = entries.filter(e=>day(e.deadline)===date).length;
      const attr = date===day()?' aria-current="date"':'';
      html += count ? '<button type="button" data-day="'+date+'" aria-pressed="'+(date===selected)+'" aria-label="'+label(date)+'，'+count+' 个项目截止"'+attr+'>'+i+'</button>' : '<span'+attr+'>'+i+'</span>';
    }
    $('#dates').innerHTML = html;
    const status=$('#monthStatus');
    status.hidden=entries.some(e=>day(e.deadline).startsWith(month));
    const next=entries.find(e=>day(e.deadline).slice(0,7)>month);
    status.innerHTML=status.hidden?'':'本月没有匹配的截止日。'+(next?'<button type="button" class="plain" data-next-month="'+day(next.deadline).slice(0,7)+'">跳至下一期</button>':'');
    $('#thisMonth').disabled=month===day().slice(0,7)&&!selected;
  }
  function changeMonth(delta) {
    const [year,m] = month.split('-').map(Number);
    month = delta ? new Date(Date.UTC(year,m-1+delta,1)).toISOString().slice(0,7) : day().slice(0,7);
    selected = ''; more = false; diary();
  }
  $('#monthStatus')?.addEventListener('click',e=>{
    if(!e.target.dataset.nextMonth)return;
    month=e.target.dataset.nextMonth;selected='';diary();
    $('#calendarTitle').focus();
  });
  $('#boardSearch')?.addEventListener('submit',e=>{
    e.preventDefault();selected='';more=true;diary();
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
    if(!selected&&(group||$('#query').value)){resetBoard();return;}
    more=selected?false:!more;selected='';diary();
  });
  $('#query')?.addEventListener('input',()=>{selected='';more=false;diary();});
  $('#agendaTabs')?.addEventListener('click',e=>{
    if(!e.target.matches('[data-group]'))return;
    group=e.target.dataset.group;selected='';more=false;diary();
  });
  $('#dates')?.addEventListener('click',e=>{
    const value = e.target.dataset.day;
    if(!value) return;
    selected = selected===value?'':value; more = !!selected; diary();
    if(innerWidth<850){$('#nextTitle').focus({preventScroll:true});$('#diary').scrollIntoView({block:'start'});}
    else $('#dates [data-day="'+value+'"]')?.focus({preventScroll:true});
  });
  function statusOf(record) {
    if(!record) return '未在当前列表中找到，请重新核对公告';
    if(record.state==='closed'||(record.deadline&&!upcoming(record.deadline))) return '报名已截止';
    if(record.deadlineConflict)return '截止日期有出入，请向主办方确认';
    if(record.state==='preview') return '预告中';
    return record.deadline ? '截止于 '+label(record.deadline) : '报名安排请查阅公告';
  }
  function renderPlans() {
    const root = $('#planList');
    if(!root) return;
    const filter = $('#planFilter').value;
    $('#exportPlan').disabled = !saved.size;
    const items = [...saved].filter(([,v])=>!filter||filter===v.stage).sort(([a],[b])=>order(catalog.get(a),catalog.get(b)));
    root.innerHTML = items.map(([id,item])=>{
      const r = catalog.get(id);
      const title = r?.title || item.title;
      return '<article class="application" data-entry="'+esc(id)+'"><div><p class="quiet">'+esc(statusOf(r))+'</p><h3>'+(r?'<a href="'+esc(r.path)+'">'+esc(title)+'</a>':esc(title))+'</h3>'+
      '<div class="app-actions">'+(r?.url?'<a href="'+esc(r.url)+'" target="_blank" rel="noopener noreferrer">官方公告</a>':'')+(ready(r)?window.calendarLink(title,r.deadline,r.url,''): '')+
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
  $('#exportPlan')?.addEventListener('click',()=>{
    const report = [...saved].map(([id,item])=>{
      const r = catalog.get(id);
      return [r?.title||item.title,item.stage+' · '+statusOf(r),r?.url||'',...tasks.map((t,i)=>(item.checks.includes(i)?'[x] ':'[ ] ')+t)].join('\n');
    }).join('\n\n');
    const link=document.createElement('a');
    link.download='OperaLab-'+day()+'.txt';
    link.href=URL.createObjectURL(new Blob(['OperaLab. 申请清单 · 意大利时间\n\n'+report],{type:'text/plain;charset=utf-8'}));
    link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),3000);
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
      saved.set(id,{title:catalog.get(id).title,stage:stages[0],checks:[]});persist('已加入申请清单');
    }
    renderPlans();
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&menu?.getAttribute('aria-expanded')==='true'){setMenu(false);menu.focus();}
  });
  window.addEventListener('storage',e=>{if(!memory&&(e.key===key||!e.key)){saved=read();sync();renderPlans();}});
  window.addEventListener('pageshow',()=>{if(!memory)saved=read();sync();renderPlans();});
  sync();
  return {trusted,validDate,auditionText,add,course,saveButton,day,upcoming,label,diary,renderPlans,safeLink,get,catalog,importBookmarks,translated};
})();
