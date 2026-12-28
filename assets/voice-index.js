/* Reference entries come from the research catalogue. Keep review status and citation checks here too. */
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const input = byId('q'), group = byId('group'), list = byId('list'), detail = byId('detail');
  const groups = {
    airway:'声道与气道',palate:'软腭与腭咽口',tongue:'舌部',larynx_cartilage:'喉软骨',
    larynx_mucosa:'喉腔与声带',intrinsic_muscle:'喉内肌',extrinsic_muscle:'喉外肌',
    velar_muscle:'软腭肌',tongue_muscle:'舌外肌',respiratory:'呼吸系统'
  };
  const muscles = {posterior_cricoarytenoid_muscle:'PCA',lateral_cricoarytenoid_muscle:'LCA',
    interarytenoid_muscle:'IA',thyroarytenoid_muscle:'TA',cricothyroid_muscle:'CT'};
  const aliases = {
    true_vocal_fold:'声带 声襞 vocal cord vocal folds',false_vocal_fold:'前庭襞 假声带 vestibular fold ventricular fold',
    glottis:'声门裂 rima glottidis', diaphragm:'膈肌 横膈 横膈膜', soft_palate:'腭帆 velum',
    velopharyngeal_port:'腭咽口',pharynx:'咽部 咽腔',thyroid_cartilage:'喉结',tongue_body:'舌头',
    posterior_cricoarytenoid_muscle:'后环杓肌', lateral_cricoarytenoid_muscle:'外侧环杓肌 侧环杓肌',
    interarytenoid_muscle:'杓斜肌 杓横肌', thyrohyoid_muscle:'甲舌骨肌',abdominal_muscles:'腹壁肌群'
  };
  const regions = {nasal_cavity:'nose',nasopharynx:'nose',soft_palate:'palate',velopharyngeal_port:'palate',
    tongue_body:'tongue',tongue_root:'tongue',oral_cavity:'tongue',pharynx:'pharynx',laryngopharynx:'pharynx',
    trachea:'trachea',lungs:'lungs',diaphragm:'diaphragm',abdominal_muscles:'abdomen',external_intercostal:'ribs'};
  const fold = text => text.normalize('NFKC').toLowerCase().replace(/[\s._-]+/g,'');
  function add(parent,tag,text,cls) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    parent.append(node);
    return node;
  }
  function link(parent,caption,url) {
    const node = add(parent,'a',caption);
    node.href = url;
    return node;
  }
  const compact = () => matchMedia('(max-width:780px)').matches;
  const scrollToDetail = () => {
    detail.focus({preventScroll:true});
    detail.scrollIntoView({block:'start'});
  };
  function setup(items,sources) {
    const refs = new Map(sources.filter(s=>Opera.safeLink(s.url).startsWith('https://')).map(s=>[s.id,s]));
    const entries = items.filter(s=>s.review_status==='verified' && s.evidence?.length &&
      s.evidence.every(code=>refs.has(code)) && !s.pending_fields?.some(k=>k==='name'||k==='evidence'));
    const index = new Map(entries.map(s=>[s.id,s]));
    if (!entries.length) throw Error('Empty catalogue');
    const words = new Map(entries.map(s=>[s.id,[...Object.values(s.name),aliases[s.id],muscles[s.id]].filter(Boolean).map(fold)]));
    const abbreviations = new Set(Object.values(muscles).map(fold));
    const start = new URLSearchParams(location.search);
    let active = index.get(start.get('id')) || index.get('true_vocal_fold') || entries[0];
    for (const [id,label] of Object.entries(groups)) group.add(new Option(label,id));
    if (Object.hasOwn(groups,start.get('g')) && (!start.has('id') || start.get('g')===active.group)) {
      group.value = start.get('g');
    }

    function display(item) {
      detail.replaceChildren();
      const bar = add(detail,'div','','entry-bar');
      add(bar,'span',groups[item.group]);
      const back = add(bar,'button','↑ 返回检索');
      back.id = 'returnList';
      back.onclick = () => {input.focus({preventScroll:true});byId('workspace').scrollIntoView();};
      const title = add(detail,'h2',item.name.zh);
      const short = muscles[item.id];
      if (short) add(title,'small','　'+short);
      add(detail,'p',item.name.en,'latin').lang = 'en';
      add(detail,'p',item.name.la,'latin-name').lang = 'la';
      const facts = add(detail,'dl','','facts');
      for (const [key,label] of Object.entries({location:'位置',function:'功能',singing_role:'歌唱关联',innervation:'神经支配',layers:'组织分层'})) {
        if (!item[key] || item.pending_fields?.includes(key)) continue;
        const row = add(facts,'div');
        add(row,'dt',label);add(row,'dd',item[key]);
      }
      const related = (item.related||[]).map(id=>index.get(id)).filter(Boolean);
      if (related.length) {
        const links = add(detail,'div','','related');
        add(links,'strong','相关结构');
        for (const other of related) {
          const a = link(links,other.name.zh,'voice-lab.html?id='+other.id);
          a.onclick = e=>{
            if (e.ctrlKey||e.shiftKey||e.altKey||e.metaKey) return;
            e.preventDefault();
            clearSearch();
            choose(other,true);
          };
        }
      }
      const actions = add(detail,'div','','hero-actions');
      const organ = regions[item.id] || ({tongue_muscle:'tongue',velar_muscle:'palate',extrinsic_muscle:'pharynx'})[item.group] || 'larynx';
      link(actions,'查看所在区域 →','voice-anatomy.html?organ='+organ);
      if (short) link(actions,'对照肌肉动作 →','larynx-mechanism.html?mode='+short.toLowerCase());
      else if (item.group.startsWith('larynx')) link(actions,'从上方看声门 →','larynx-mechanism.html#glottis');
      const drawer = add(detail,'details','','drawer');
      add(drawer,'summary','参考文献');
      const ul = add(drawer,'ul','','sources');
      for (const code of item.evidence) {
        const src = refs.get(code);
        const a = link(add(ul,'li'),src.title+' ↗',src.url);
        a.target = '_blank';a.rel = 'noopener noreferrer';
      }
    }
    function highlight(center) {
      for (const b of list.children) {
        if (b.dataset.id!==active?.id) {b.removeAttribute('aria-current');continue;}
        b.setAttribute('aria-current','true');
        if (center) list.scrollTop += b.getBoundingClientRect().top-list.getBoundingClientRect().top-
          (list.clientHeight-b.offsetHeight)/2;
      }
    }
    function saveAddress() {
      const url = new URL(location.href);
      url.hash = '';
      if (active) url.searchParams.set('id',active.id);
      else url.searchParams.delete('id');
      if (group.value!=='all') url.searchParams.set('g',group.value);
      else url.searchParams.delete('g');
      history.replaceState(null,'',url);
    }
    function choose(item,jump=false) {
      active = item;
      if (jump) results();
      else {display(active);highlight(false);saveAddress();}
      if (jump||compact()) scrollToDetail();
    }
    function results(updateAddress=true) {
      const q = fold(input.value);
      // TA, CT and IA are muscle abbreviations, even when they occur inside other words.
      const matches = entries.filter(s=>(group.value==='all'||group.value===s.group) &&
        (abbreviations.has(q) ? muscles[s.id]?.toLowerCase()===q : words.get(s.id).some(w=>w.includes(q))));
      const exact = s => [s.name.zh,s.name.en,s.name.la,muscles[s.id],...(aliases[s.id]||'').split(' ')].some(v=>v&&fold(v)===q);
      if (q) matches.sort((a,b)=>Number(exact(b))-Number(exact(a)));
      if (q || !matches.includes(active)) active = matches[0];
      list.replaceChildren();
      byId('total').textContent = matches.length+' 项';
      byId('empty').hidden = Boolean(matches.length);
      list.hidden = !matches.length;
      detail.hidden = !matches.length;
      for (const item of matches) {
        const b = add(list,'button','','item');
        b.dataset.id = item.id;
        add(b,'span',item.name.zh+(muscles[item.id]?' · '+muscles[item.id]:''));
        add(b,'small',item.name.en).lang = 'en';
        b.onclick = ()=>choose(item);
      }
      if (active) {display(active);highlight(true);}
      else detail.replaceChildren();
      if (updateAddress) saveAddress();
    }
    function clearSearch() {input.value = '';group.value = 'all';}
    input.oninput = ()=>results();
    input.onkeydown = e=>{if(e.key==='Enter'&&active) scrollToDetail();};
    group.onchange = ()=>results();
    byId('reset').onclick = ()=>{clearSearch();results();input.focus();};
    results(false);
    if (start.has('id') && index.has(start.get('id')) && compact()) scrollToDetail();
  }
  async function load() {
    try {
      const [catalogue,sources] = await Promise.all(['data/voice-structures.json','research/evidence.json'].map(async path=>{
        const response = await fetch(path,{cache:'no-store'});
        if (!response.ok) throw Error('Unavailable catalogue');
        return response.json();
      }));
      setup(catalogue.structures,sources.sources);
    } catch {
      detail.replaceChildren();
      add(detail,'p','暂时无法读取结构或文献，请稍后重试。');
      const retry = add(detail,'button','重新读取','load-model');
      retry.onclick = () => {retry.disabled = true;load();};
    }
  }
  load();
})();
