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
    actions:{listWorkflowRunsForRepo:async()=>({data:{workflow_runs:runs.slice(0,100)}}),
      listJobsForWorkflowRun:async()=>({data:{jobs:[{name:'build',conclusion:"failure",
        steps:[{name:"Run tests",conclusion:"failure"}]}]}})},
    pulls:{list:async()=>({data:[]})},
    issues:{listForRepo:async()=>({data:existing?[queue]:[]}),
      update:async()=>{writes++;},create:async()=>{writes++;return {data:queue};}}
  }};
  github.paginate=async (api,args)=>{
    assert.equal(api,github.rest.actions.listWorkflowRunsForRepo);
    assert.equal(args.per_page,100);
    return runs.slice(0,1000);
  };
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

test('a timeout beyond page one survives a green manual check and a push',async()=>{
  const failure={name:'Self-heal failed automations',workflow_id:1,id:2,run_number:8,
    status:'completed',created_at:'2026-12-24T11:00:00Z',head_branch:'main',event:'schedule',conclusion:'timed_out'};
  const date='2026-12-24T17:23:37Z';
  const recent={...failure,conclusion:'success',created_at:'2026-12-24T13:00:00Z'};
  const runs=Array.from({length:100},(_,i)=>({...recent,event:i%2?'push':'workflow_dispatch',id:i+3}));
  const {result,writes}=await review([...runs,failure],date,{preview:true});
  assert.equal(writes,0);
  assert.match(result,/last 24 hours: 101/);
  assert.match(result,/conclusion: timed_out/);
  assert.match(result,/scheduled.*0\/1/i);
  assert.doesNotMatch((await review([failure,recent],date)).result,/Investigate failed/);
  assert.match((await review([failure,{...recent,conclusion:'cancelled'}],date)).result,/Investigate failed/);
  assert.match((await review([failure,{...recent,event:'workflow_dispatch'}],date)).result,/Investigate failed/);
});

test('missing history and unknown retry outcomes cannot claim recovery',async()=>{
  const date='2026-12-24T17:23:37Z';
  const current={name:'Daily source refresh',event:'schedule',head_branch:'main',run_attempt:2};
  const {result}=await review([{...current,conclusion:'success'}, {...current,conclusion:'failure'},
    {...current,conclusion:null},{...current,event:'pull_request',conclusion:'success'}],date);
  assert.match(result,/Scheduled repeat attempts.*1 succeeded, 1 failed, 1 pending or other/);
  const capped=await review(Array.from({length:1000},()=>({conclusion:'success'})),date);
  assert.match(capped.result,/history may be truncated/);
  assert.doesNotMatch(capped.result,/No failed workflows/);
});
