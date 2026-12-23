const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');

async function summary(runs, date) {
  const script = readFileSync('.github/workflows/project-agent-daily-review.yml','utf8')
    .split('            // Summarize the existing API sample only.')[1].split('\n').slice(1).join('\n');
  let result;
  const core = {summary: {
    addHeading(){return this;},
    addRaw(text){result=text; return this;},
    write(){}
  }};
  await runInNewContext('(async()=>{'+script+'})()', {core, body:'existing review', runs, now:new Date(date)});
  return result;
}

test('daily REA summary distinguishes skipped, retries and missing measurements', async () => {
  const output = await summary([
    {conclusion:'success',run_attempt:2,run_started_at:'2026-06-01T10:00:00Z',updated_at:'2026-06-01T10:01:00Z'},
    {conclusion:'failure',run_attempt:1},
    {conclusion:'skipped'}
  ], '2026-06-01');
  for(const text of ['existing review','1/2 (50.0%)','pending: 1','runs: 1','60.0 s (n=1)','Weekly:', 'Monthly:'])
    assert.ok(output.includes(text), text);
  const empty = await summary([], '2026-06-02');
  assert.match(empty,/failures: unmeasured/);
  assert.doesNotMatch(empty,/Weekly:|Monthly:|NaN|0%/);
});
