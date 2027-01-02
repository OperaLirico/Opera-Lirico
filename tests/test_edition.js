const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('namesakes retain stable links and work names across composers and editions', async () => {
  const {music,distinguishEditions}=await import('../scripts/public-catalog.mjs');
  const rows=['F. Ries','F. Schubert','F. Schubert'].map((composer,index)=>
    music({title:'Wiegenlied',composer,editionId:'score-'+index}));
  rows.push(music({title:'Lied',composer:'F. Ries',editionId:'only'}));
  distinguishEditions(rows);
  assert.equal(rows[0].title,'Wiegenlied · F. Ries');
  assert.equal(rows[1].title,'Wiegenlied · F. Schubert · 版本 score-1');
  assert.equal(rows[2].schema.name,'Wiegenlied');
  assert.equal(rows[2].id,'score-2');
  assert.equal(rows[3].title,'Lied');
  assert.equal(new Set(rows.map(r=>r.title)).size,4);
  assert.equal(new Set(rows.map(r=>r.summary.slice(0,155))).size,4);
});

function edition(storage = new Map(), query = () => null) {
  const handlers = {};
  const window = { addEventListener() {} };
  const ctx = {
    window, Intl, URL, AbortController, setTimeout: () => 1, clearTimeout() {},
    document: {
      addEventListener(type, fn) {handlers[type] = fn;},
      querySelector: query, querySelectorAll: () => []
    },
    localStorage: {
      getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value)
    }
  };
  vm.runInNewContext(fs.readFileSync('edition.js', 'utf8'), ctx);
  return {api:window.Opera, handlers};
}
const key='operalab.applications.v1';

test('chamber pianist job queries preserve the speciality and the employer filter',()=>{
  const {api}=edition();
  for(const name of ['Klavier-Kammermusik','piano chamber music','Musique de chambre – profil recherché pianiste']){
    const q=api.subjectQuery(name+' jobs');
    assert.equal(q.id,'collaborative_piano');
    assert.deepEqual(Array.from(api.termsFor(q.text)),['室内乐','招聘']);
  }
  assert.equal(api.subjectQuery('钢琴教学岗').id,'piano');
  assert.equal(api.subjectQuery('歌剧艺术指导').id,'opera_coaching');
});

test('one verified programme must match city, degree and discipline together',()=>{
  const {api}=edition();
  const rows=[{search:'罗马 roma',programs:[
    {title:'钢琴 · 本科',disciplines:['piano']},
    {title:'歌剧艺术指导 · 硕士',disciplines:['opera_coaching']},
    {title:'艺术指导 · 硕士',disciplines:['opera_coaching']}]},{search:'罗马 硕士'}];
  const query=(text,filter='')=>{
    const {id,text:rest}=api.subjectQuery(text);
    return api.directoryMatches(rows,api.termsFor(rest),id,filter);
  };
  assert.equal(query('钢琴 硕士').length,0);
  assert.equal(query('艺术指导 硕士').length,1);
  assert.equal(query('艺术指导 硕士','piano').length,0);
  assert.equal(query('罗马钢琴本科').length,1);
  assert.equal(query('Pianoforte triennio').length,1);
  assert.equal(query('Milano 艺术指导').length,0);
  assert.equal(query('艺术指导').length,1);
  assert.equal(query('').length,0);
  assert.equal(api.subjectQuery('Opernkorrepetition').id,'opera_coaching');
  assert.equal(api.subjectQuery('Liedgestaltung für Klavier').id,'collaborative_piano');
});

test('programme listings, confirmed deadlines and uncertain applications stay distinct',()=>{
  const {api}=edition();
  const p={application_open_date:'2027-01-11',application_deadline_date:'2027-02-17'};
  assert.match(api.programStatus({},'2027-01-11'),/已开设/);
  assert.match(api.programStatus(p,'2027-01-10'),/预告/);
  assert.match(api.programStatus(p,'2027-01-11'),/报名期内/);
  assert.match(api.programStatus(p,'2027-02-18'),/已截止/);
  const item={confirmation_required:true,application_deadline_date:'2099-12-31',tracks:[{role:'钢琴'}]};
  assert.equal(api.statusLabel(item),'报名待确认');
  assert.equal(api.directions(item)[0].state,'待确认');
  assert.equal(api.statusLabel({...item,application_deadline_date:'2000-01-01'}),'报名截止');
  assert.equal(api.funding({benefits_zh:'税前日薪 60 欧元'}),'有薪岗位');
  assert.equal(api.funding({fee_eur:0}),'');
  const piano={disciplines:['piano'],benefits_zh:'有奖学金',application_deadline_date:'2099-12-31'};
  assert.equal(api.funding({tracks:[piano]},'vocal'),'');
  assert.equal(api.funding({tracks:[piano]},'piano'),'可申请奖学金');
  assert.equal(api.funding({tracks:[{...piano,application_deadline_date:'2000-01-01'}]}),'');
});

test('verified cross-border programmes stay separate from the Italian admission pool',()=>{
  const {Opera}=require('../edition.js');
  const read=name=>JSON.parse(fs.readFileSync('data/'+name+'.json','utf8'));
  const ids=new Set(read('europe_institutions').items.map(i=>i.id));
  const programs=read('conservatori_manual').programs.filter(p=>p.institution_id);
  assert.ok(programs.length>=8);
  for(const p of programs){
    assert.ok(ids.has(p.institution_id));
    assert.ok(!p.number&&Opera.safeLink(p.source_url).startsWith('https://'));
    if(p.application_deadline_date)assert.ok(p.id&&p.window_evidence&&p.timezone);
  }
  const windows=programs.filter(p=>p.intake==='2027/28 冬季学期');
  assert.equal(windows.find(p=>p.disciplines.includes('opera_coaching')).application_deadline_date,'2027-02-17');
  assert.equal(windows.find(p=>p.disciplines.includes('piano')).application_deadline_date,'2027-04-07');
  const entries=read('opportunities').items.filter(i=>i.id==='zinetti-futuri-interpreti-2027');
  assert.equal(entries.length,1);
  assert.deepEqual(entries[0].disciplines,['piano']);
  assert.equal(entries[0].tracks.length,2);
  assert.equal(entries[0].application_deadline_date,'2027-04-02');
});

test('Rome date conversions respect winter, summer and date-only announcements', () => {
  const {api} = edition();
  assert.equal(api.day('2027-01-18T23:15:00Z'),'2027-01-19');
  assert.equal(api.day('2027-07-18T22:15:00Z'),'2027-07-19');
  assert.equal(api.label('2027-01-19'),'2027 年 1 月 19 日');
  assert.match(api.label('2027-01-18T23:15:00Z'),/00:15/);
  assert.equal(api.label(''),'报名截止日期暂未公布');
  assert.equal(api.upcoming(''),false);
  assert.equal(api.upcoming('2000-01-01'),false);
  assert.equal(api.upcoming('2999-12-31'),true);
});

test('legacy saves migrate once and removed projects are not restored on refresh', () => {
  const storage=new Map([['operaSaved',JSON.stringify(['opera','course'])]]);
  const {api,handlers}=edition(storage,selector=>selector==='#saveNotice'?{}:null);
  api.add({id:'call:opera',title:'歌剧比赛'});
  api.course({id:'course',title_zh:'米兰大师班',location:'Milano',teacher:'Kunde'},'open');
  api.importBookmarks();
  const saved=new Map(JSON.parse(storage.get(key)));
  assert.equal(saved.get('course:course').title,'米兰大师班');
  assert.equal(saved.get('call:opera').stage,'已收藏');
  assert.equal(saved.size,2);
  handlers.click({target:{closest:()=>({dataset:{bookmark:'call:opera'}})}});
  const reloaded=edition(storage).api;
  reloaded.importBookmarks();
  assert.equal(JSON.parse(storage.get(key)).length,1);
});

test('search aliases and instructors work for published course data', () => {
  const {api}=edition();
  const id=api.course({id:'winter',location:'Nardò, Puglia, Italia',teacher:'S. Singer',title:'Winter'},'preview');
  const course=api.catalog.get(id);
  assert.match(course.search,/纳尔多/);
  assert.match(course.search,/nardo/);
  assert.match(course.search,/singer/);
  assert.equal(course.state,'preview');
  assert.equal(course.deadline,'');
  assert.match(api.translated('Milano, Italia'),/米兰/);
});

test('bookmark rendering escapes titles and only permits external web links', () => {
  const {api}=edition();
  const id=api.add({id:'call:1',title:'" <script> (test)',url:'javascript:void(0)'});
  assert.equal(api.catalog.get(id).url,'');
  assert.equal(api.safeLink('data:text/plain,foo'),'');
  assert.equal(api.safeLink('https://user:pass@example.org'),'');
  assert.equal(api.safeLink('https://example.org'),'https://example.org/');
  assert.doesNotMatch(api.saveButton(id),/<script>/);
  assert.match(api.saveButton(id),/&lt;script&gt;/);
});

test('official evidence must identify the record, with a real, unambiguous deadline',()=>{
  const {api}=edition();
  const url='https://festival.example.org/rules.pdf';
  const checked_at='2025-01-03T08:30:00+01:00';
  const row={id:'a',title:'A',publisher_status:'official',review_status:'verified',publication_status:'published',source_url:url,checked_at,
    application_deadline_date:'2028-02-29',evidence:[{url,checked_at,excerpt:'Art. 4'}]};
  assert.equal(api.trusted(row),true);
  for(const override of [{publication_status:'draft'},{review_status:'pending_manual_review'},
    {evidence:[]},{evidence:[{url:'https://other.example.org/',checked_at,excerpt:'details'}]},
    {evidence:[{url,checked_at,excerpt:'  '}]},{application_deadline_date:'2027-02-29'},
    {application_deadline_at:'2028-02-29T13:00:00+01:00'},{application_deadline_at:'2028-02-29T13:00',application_deadline_date:null},
    {application_open_at:'2028-03-20T08:00:00+01:00'}])assert.equal(api.trusted({...row,...override}),false);
});

test('Audition labels are localized in the UI and names in the source stay intact',()=>{
  const {api}=edition();
  const original={id:'a',title_zh:'声乐试唱',title:'Audizione'};
  const id=api.course(original,'open');
  assert.equal(api.catalog.get(id).title,'声乐试镜');
  assert.equal(original.title_zh,'声乐试唱');
  assert.equal(api.auditionText('视唱练耳'),'视唱练耳');
});

test('identically titled courses retain their own dates, works, and application links',()=>{
  const {api}=edition();
  const rows=[
    ['spring','2027-03-15','2027-03-29','2027-04-02','《纳布科》','2027年3月29日—4月2日'],
    ['summer','2027-05-31','2027-06-14','2027-06-18','《假面舞会》','2027年6月14日—18日']
  ];
  for(const [id,deadline,start,end,work,period] of rows){
    const key=api.course({id,title:'Leo Nucci',application_deadline_date:deadline,focus_zh:work,
      start_at:start+'T00:00:00+02:00',end_at:end+'T23:59:00+02:00'},'open');
    const course=api.catalog.get(key);
    assert.equal(course.session,'课程日期 '+period);
    assert.equal(course.deadline,deadline);
    assert.equal(course.repertoire,work);
    assert.ok(course.search.includes(work));
    assert.ok(course.path.includes('id='+id+'#'));
    assert.ok(api.saveButton(key).includes(period));
  }
});

test('sessions use Rome dates and never infer course dates from a deadline or an expected announcement',()=>{
  const {api}=edition();
  assert.equal(api.courseDates({start_at:'2027-12-30T23:00:00Z',end_at:'2028-01-02T18:00:00Z'}),'2027年12月31日—2028年1月2日');
  assert.equal(api.courseDates({application_deadline_date:'2027-03-01'}),'');
  assert.equal(api.courseDates({date_label_zh:'2027年3月（具体日期待公布）'}),'2027年3月');
  assert.equal(api.courseDates({date_label_zh:'2026–2027学年；具体课程日期预计于2026年12月10日公布'}),'2026–2027学年');
  const id=api.add({id:'trial',eventLabel:'试镜日期',event:'2027-02-01T23:30:00Z',eventEnd:'2027-02-02T10:00:00Z'});
  assert.equal(api.catalog.get(id).session,'试镜日期 2027年2月2日');
});

test('backups round-trip only progress and validate every item before import',()=>{
  const {parseBackup,backupText}=require('../edition.js').Opera;
  const item={title:'米兰 · 第 3 期',stage:'准备中',checks:[0,2]};
  const entries=[['call:opera-1',item],['course:studio',item],['school:102',item]];
  const json=backupText(new Map(entries));
  assert.deepEqual([...parseBackup(json)],entries);
  const pack=items=>JSON.stringify({...JSON.parse(json),items});
  assert.deepEqual([...parseBackup(pack([['school:102',{...item,url:'https://example.net'}]]))],[entries[2]]);
  for (const bad of [null,['call:x'],['call:opera-1',item],['javascript:x',item],['call:<x>',item],
    ['call:x',{...item,stage:'missing'}],['school:x',{...item,checks:[0,4]}],
    ['call:x',{...item,checks:[1,1]}],['course:x',{...item,checks:['1']}]
  ]) assert.throws(()=>parseBackup(pack([...entries,bad])));
  for (const bad of ['{','[]',json.replace('"version":1','"version":2'),json.replace('applications','other')])
    assert.throws(()=>parseBackup(bad));
});

test('study links require a valid edition digest and a real page in that edition',()=>{
  const {studyLink}=require('../edition.js').Opera;
  const item={studyId:'mutopia-435',scorePages:2,scoreSha256:'c'.repeat(64)};
  assert.equal(studyLink(item,2),'#music-library/mutopia-435/2/'+item.scoreSha256);
  for (const n of [0,-1,'1',1.5,NaN,3]) assert.equal(studyLink(item,n),'');
  assert.equal(studyLink({...item,studyId:'bad/id'}),'');
  assert.equal(studyLink({...item,scoreSha256:'abc'}),'');
});

test('one bounded score read retry, including a stalled body, never on a corrupt response or a retired request',async()=>{
  async function run(first, second, current=()=>true) {
    const responses=[first,second], context={module:{exports:{}},Intl,URL,AbortController,clearTimeout(){}};
    let timeout;
    context.setTimeout=(fn,ms)=>{if(ms===15000) timeout=fn;else fn()};
    context.fetch=async (path,options)=>{
      assert.equal(options.redirect,'error');
      const status=responses.shift();
      if(status==='stalled') return {ok:true,json(){
        timeout();
        throw options.signal.reason;
      }};
      return new Response(status===200?'{"ready":true}':'invalid',{status});
    };
    vm.runInNewContext(fs.readFileSync('edition.js','utf8'),context);
    return context.module.exports.Opera.readStudy('data/study/index.json',res=>res.json(),current);
  }
  for(const status of [502,503,504,'stalled'])assert.deepEqual(await run(status,200),{ready:true});
  await assert.rejects(run(503,503),/HTTP 503/);
  await assert.rejects(run('stalled','stalled'),{name:'AbortError'});
  for(const status of [404,429,500]) await assert.rejects(run(status,200),new RegExp('HTTP '+status));
  await assert.rejects(run(201,200),SyntaxError);
  let live=true;
  await assert.rejects(run(503,200,()=>{const was=live;live=false;return was}),/Reader closed/);
});

test('one activity can have different direction deadlines and fees',()=>{
  const {api}=edition();
  const record={disciplines:['piano','vocal'],tracks:[
    {disciplines:['vocal'],role:'Singers',application_deadline_date:'2000-01-01'},
    {disciplines:['piano'],role:'Solo',fee_label_zh:'€20',application_deadline_date:'2099-01-01'}
  ]};
  assert.equal(api.application(record,'').application_deadline_date,'2099-01-01');
  assert.equal(api.directions(record,'piano').length,1);
  assert.match(api.directionText(api.directions(record,'piano')[0]),/€20/);
  assert.equal(api.statusLabel(api.application(record,'vocal')),'报名截止');
  assert.equal(api.localDay({timezone:'America/New_York'},new Date('2027-01-02T03:00Z')),'2027-01-01');
  assert.equal(api.subjectLabel({}),'声乐');
});

test('searching for artists uses application data rather than offered accompaniment',()=>{
  const {api}=edition();
  const singer={title:'声乐比赛，主办方提供钢琴伴奏'};
  for(const name of ['合作钢琴','钢琴伴奏','钢伴','pianista accompagnatore','pianista accompagnatrice','accompagnamento pianistico','collaborative pianist']){
    const result=api.subjectQuery(name+' 锡耶纳');
    assert.equal(result.id,'collaborative_piano',name);
    assert.equal(result.text,'锡耶纳');
    assert.equal(api.fits(singer,result.id),false);
  }
  for(const q of ['声乐艺术指导','排练钢琴','maestro collaboratore','maestra sostituta','répétiteur']){
    assert.equal(api.subjectQuery(q).id,'opera_coaching',q);
  }
  for(const name of ['maestra collaboratrice pianistica','maestro collaboratore pianistico']) {
    assert.equal(api.subjectQuery(name).id,'collaborative_piano',name);
    assert.equal(api.subjectQuery(name).text,'',name);
  }
  assert.equal(api.subjectQuery('corso pianistico').id,'piano');
  assert.equal(api.subjectQuery('钢琴比赛').text,'比赛');
  assert.equal(api.subjectQuery('pianoforte').id,'piano');
  assert.equal(api.subjectQuery('pianosa').id,'');
  assert.equal(api.subjectQuery('男中音').text,'男中音');
});

test('European course searches match applicants and bilingual place names', () => {
  const {api}=edition();
  for(const [term,id] of [
    ['Korrepetition','opera_coaching'],['Chef de chant','opera_coaching'],
    ['Pianiste accompagnatrice','collaborative_piano'],['Liedbegleitung','collaborative_piano'],
    ['钢伴','collaborative_piano'],['Klavier','piano'],['chant lyrique','vocal'],
    ['Gesang','vocal'],['accompagnement au piano','collaborative_piano'],
  ]) assert.equal(api.subjectQuery(term).id,id,term);
  const course={id:'wien',country:'AT',city:'Wien',title:'Winter',disciplines:['piano','vocal']};
  const item=api.catalog.get(api.course(course,'open'));
  for(const query of ['Vienna Gesang','奥地利钢琴','Österreich Meisterkurs für Klavier','Masterclass de piano Wien']){
    const subject=api.subjectQuery(query);
    assert.ok(api.fits(item,subject.id));
    assert.ok(api.termsFor(subject.text).every(term=>item.search.includes(term)),query);
  }
  assert.equal(api.fits(item,api.subjectQuery('Liedbegleitung').id),false);
});

test('course pages and the calendar share venue dates around midnight', async () => {
  const {api}=edition();
  const london={timezone:'Europe/London',start_at:'2027-07-19T23:15:00+01:00',end_at:'2027-07-22T23:59:00+01:00'};
  assert.equal(api.courseDates(london),'2027年7月19日—22日');
  assert.equal(api.localDay(london,new Date('2027-07-19T22:15:00Z')),'2027-07-19');
  assert.equal(api.courseDay(london,'2027-07-19'),'2027-07-19');
  const {event}=await import('../scripts/public-catalog.mjs');
  const example=JSON.parse(fs.readFileSync('data/masterclasses.json')).items.find(x=>x.publication_status==='published');
  assert.match(event({...example,...london},true).summary,/2027-07-19 至 2027-07-22/);
});

test('European calls match application disciplines across languages',()=>{
  const {api}=edition();
  for(const [text,subject,rest] of [
    ['Nancy pianiste - chef·fe de chant','opera_coaching','nancy'],
    ['Österreich Gesangswettbewerb','vocal','osterreich 比赛'],
    ['Deutschland Klavierwettbewerb','piano','deutschland 比赛'],
    ['Paris concours de chant-piano','collaborative_piano','paris 比赛'],
    ['Concours international de piano','piano','比赛']
  ]){
    const q=api.subjectQuery(text);
    assert.equal(q.id,subject,text);
    assert.equal(q.text,rest,text);
  }
  assert.match(api.coursePlace({country:'AT',city:'Wien'}),/Vienna/);
});

test('UK deadlines keep one instant across local days, plans and public pages',async()=>{
  const {Opera}=require('../edition.js');
  const {event}=await import('../scripts/public-catalog.mjs');
  const raw='2027-01-25T00:59:00+01:00';
  const record={timezone:'Europe/London'};
  assert.equal(Opera.localCutoff(record,raw),'英国时间 1月24日 23:59');
  assert.match(Opera.deadlineLabel(record,raw),/25 日 00:59（意大利时间） · 英国时间 1月24日 23:59/);
  assert.equal(Opera.localCutoff(record,'2027-07-14T01:00:00+02:00'),'英国时间 7月14日 00:00');
  assert.equal(Opera.localCutoff(record,'2027-01-25'),'');
  assert.equal(Opera.localCutoff({timezone:'Europe/Paris'},raw),'');
  const sample=require('../data/opportunities.json').items.find(i=>i.id==='kathleen-ferrier-awards-2027');
  assert.equal(Date.parse(sample.application_deadline_at),Date.parse('2027-01-24T23:59:00Z'));
  const detail=event({...sample,publication_status:'published'});
  assert.match(detail.facts.find(([k])=>k==='报名截止')[1],/英国时间 1月24日 23:59/);
  assert.equal(detail.facts.filter(([k])=>k==='申请方向').length,2);
});
