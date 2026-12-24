const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');

// Run the whole checked-in script. Inject the clock, never its computed values.
async function review(runs, date, {preview=false, existing=false}={}) {
  const script = readFileSync('.github/workflows/project-agent-daily-review.yml','utf8')
    .split('          script: |\n')[1];
  let result, writes=0;
  const core = {info(){}, summary: {
    addHeading(){return this;},
    addRaw(text){result=text; return this;},
    write(){}
  }};
  const queue={number:108,title:"OperaLab. — project agent task queue"};
  const github={rest:{
    actions:{listWorkflowRunsForRepo:async()=>({data:{workflow_runs:runs}}),
      listJobsForWorkflowRun:async()=>({data:{jobs:[{name:'build',conclusion:"failure",
        steps:[{name:"Run tests",conclusion:"failure"}]}]}})},
    pulls:{list:async()=>({data:[]})},
    issues:{listForRepo:async()=>({data:existing?[queue]:[]}),
      update:async()=>{writes++;},create:async()=>{writes++;return {data:queue};}}
  }};
  const context={repo:{owner:'owner',repo:'repo'},eventName:preview?'workflow_dispatch':'schedule',
    payload:{inputs:{preview:String(preview)}}};
  const Clock=class extends Date {static now(){return Date.parse(date);}};
  await runInNewContext('(async()=>{'+script+'})()', {core,context,github,Date:Clock});
  return {result,writes};
}

test('daily REA summary distinguishes skipped, retries and missing measurements', async () => {
  const {result:output} = await review([
    {conclusion:'success',run_attempt:2,run_started_at:'2026-06-01T10:00:00Z',updated_at:'2026-06-01T10:01:00Z'},
    {conclusion:'failure',run_attempt:1},
    {conclusion:'skipped'}
  ], '2026-06-01');
  for(const text of ['daily project review','1/2 (50.0%)','pending: 1','runs: 1','60.0 s (n=1)','Weekly:', 'Monthly:'])
    assert.ok(output.includes(text), text);
  const {result:empty} = await review([], '2026-06-02');
  assert.match(empty,/failures: unmeasured/);
  assert.doesNotMatch(empty,/Weekly:|Monthly:|NaN|0%/);
});

test('a skipped run or green PR cannot mask a scheduled failure; replay never posts', async()=>{
  const failure={name:'Daily source refresh',workflow_id:1,id:2,run_number:8,
    status:'completed',created_at:'2026-12-24T11:00:00Z',head_branch:'main',event:'schedule',conclusion:'failure'};
  const runs=[failure,{...failure,conclusion:'skipped',created_at:'2026-12-24T12:00:00Z'},
    {...failure,conclusion:'success',event:'pull_request',created_at:'2026-12-24T13:00:00Z'}];
  const date='2026-12-24T17:23:37Z';
  for (const existing of [false,true]) {
    const replay=await review(runs,date,{existing,preview:true});
    assert.equal(replay.writes,0);
    assert.match(replay.result,/Failed step: build \/ Run tests/);
    assert.equal((await review(runs,date,{existing})).writes,1);
  }
  runs.push({...failure,conclusion:'success',created_at:'2026-12-24T14:00:00Z'});
  assert.equal((await review(runs,date)).writes,0);
});
