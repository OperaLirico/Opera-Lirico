const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');

const app = fs.readFileSync('app.js', 'utf8');
function section(start, end) {
  const from = app.indexOf(start);
  const to = app.indexOf(end, from);
  assert.notEqual(from, -1, `missing source marker: ${start}`);
  assert.notEqual(to, -1, `missing source marker: ${end}`);
  return app.slice(from, to);
}
const normalize = section('function normalizeSearch', 'function editDistance');
const parser = section('function parseOpportunityIntent', 'function renderCalls');
const api = vm.runInNewContext(`${normalize}\n${parser}\n({parseOpportunityIntent, ageMatchesOpportunity})`);

test('Chinese search phrase extracts age, tenor, free fee, competition and Italy', () => {
  const intent = api.parseOpportunityIntent('30岁 男高音 免费 比赛 意大利');
  assert.equal(intent.voice, 'tenor');
  assert.equal(intent.type, 'vocal_competition');
  assert.equal(intent.age.min, 30);
  assert.equal(intent.age.max, 30);
  assert.equal(intent.free, true);
  assert.equal(intent.terms, 'italia');
});

test('Italian search phrase extracts voice, audition type and age range', () => {
  const intent = api.parseOpportunityIntent('tenore audition 25-30 anni');
  assert.equal(intent.voice, 'tenor');
  assert.equal(intent.type, 'opera_role');
  assert.equal(intent.age.min, 25);
  assert.equal(intent.age.max, 30);
  assert.equal(intent.free, false);
});

test('age matching checks the complete requested age range', () => {
  const query = { min: 25, max: 30 };
  assert.equal(api.ageMatchesOpportunity(query, { ageMin: 18, ageMax: 35 }), true);
  assert.equal(api.ageMatchesOpportunity(query, { ageMin: 26, ageMax: 35 }), false);
  assert.equal(api.ageMatchesOpportunity(query, { ageMin: 18, ageMax: 29 }), false);
});

test('unknown age limits are retained for transparent manual checking', () => {
  assert.equal(api.ageMatchesOpportunity({ min: 30, max: 30 }, { ageMin: null, ageMax: null }), true);
});

test('open calls default to the complete current opportunity list without search controls', () => {
  const html = fs.readFileSync('index.html', 'utf8');
  const render = section('function renderCalls()', '/* ---------- conservatories ---------- */');
  assert.equal(html.includes('id="opportunitySearch"'), false);
  assert.equal(html.includes('id="opportunityTypeFilter"'), false);
  assert.equal(html.includes('id="opportunityVoiceFilter"'), false);
  assert.match(render, /box\.innerHTML=current\.length\?current\.map/);
  assert.doesNotMatch(render, /current\.filter\(/);
});

const calendar=vm.runInNewContext(fs.readFileSync('deadline-calendar.js','utf8')+'\n deadlineCalendar',{TextEncoder});
test('calendar exports Rome time as UTC and folds UTF-8 safely',()=>{
  const result=calendar('试唱'.repeat(60),'2026-12-17T13:00:00+01:00','https://example.org/');
  assert.match(result,/DTSTART:20261217T120000Z/);
  assert.ok(result.split('\r\n').every(line=>Buffer.byteLength(line)<=75));
  assert.ok(result.replace(/\r\n /g,'').includes('试唱'.repeat(60)));
});
test('date-only calls have no invented time and titles cannot insert properties',()=>{
  const result=calendar('课\nATTENDEE:test','2027-01-22','https://example.org/');
  assert.match(result,/DTSTART;VALUE=DATE:20270122/);
  assert.ok(!result.includes('\nATTENDEE:'));
  assert.ok(result.includes('TRIGGER:-P1D'));
});

test('calendar titles and alarms identify the session without moving the application deadline',()=>{
  const args=['大师班','2027-05-31','https://example.org/',new Date('2027-01-01T00:00:00Z')];
  const session='课程日期 2027年6月14日—18日';
  const out=calendar(...args,session).replace(/\r\n /g,'');
  assert.ok(out.includes('SUMMARY:报名截止 · 大师班 · '+session));
  assert.ok(out.includes('DESCRIPTION:大师班 · '+session+' · 明天报名截止'));
  assert.ok(out.includes('DTSTART;VALUE=DATE:20270531'));
  assert.equal(out.match(/UID:.+/)[0],calendar(...args).match(/UID:.+/)[0]);
  assert.doesNotMatch(calendar(...args,session+'\r\nATTENDEE:test'),/\nATTENDEE:/);
});

test('audition search supports both 试镜 and the legacy term',()=>{
  for (const term of ['试镜','歌剧试镜','试唱','audizioni']) {
    const result=api.parseOpportunityIntent('女高音 '+term);
    assert.equal(result.voice,'soprano');
    assert.equal(result.type,'opera_role');
    assert.equal(result.terms,'');
  }
});

test('an ISO calendar date is not an implicit age range',()=>{
  const result=api.parseOpportunityIntent('Spoleto 2027-01-30');
  assert.equal(result.age,null);
  assert.equal(result.terms,'spoleto 2027 01 30');
});
test('Latin voice and fee aliases cannot consume parts of words',()=>{
  const result=api.parseOpportunityIntent('Bassano Freedom');
  assert.equal(result.voice,null);
  assert.equal(result.free,false);
  assert.equal(result.terms,'bassano freedom');
});
test('choir search recognises both Italian and compound Chinese queries',()=>{
  for(const [query,term] of [['coro Genova','genova'],['热那亚合唱团招募','热那亚']]){
    const result=api.parseOpportunityIntent(query);
    assert.equal(result.type,'choir');
    assert.equal(result.terms,term);
  }
});
