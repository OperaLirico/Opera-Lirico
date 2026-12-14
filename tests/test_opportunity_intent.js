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
  assert.match(render, /box\\.innerHTML=current\\.length\\?current\\.map/);
  assert.doesNotMatch(render, /current\\.filter\\(/);
});
