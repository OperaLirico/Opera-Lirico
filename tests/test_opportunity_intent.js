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
const parser = section('function parseOpportunityIntent', 'function assessOpportunityFit');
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


test('eligibility assessment distinguishes match, mismatch and missing evidence', () => {
  const helper = section('function assessOpportunityFit', 'function renderCalls');
  const fit = vm.runInNewContext(`${normalize}\n${parser}\n${helper}\nassessOpportunityFit`);
  const query = api.parseOpportunityIntent('30岁 男高音 免费 比赛');
  assert.equal(fit(query, {voiceTypes:['tenor'], ageMin:25, ageMax:35, feeEur:0}).status, '符合条件');
  assert.equal(fit(query, {voiceTypes:['baritone'], ageMin:25, ageMax:35, feeEur:0}).status, '不符合');
  assert.equal(fit(query, {voiceTypes:['tenor'], ageMin:null, ageMax:null, feeEur:null}).status, '信息不足');
});
