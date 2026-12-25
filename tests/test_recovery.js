const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const AsyncFunction=Object.getPrototypeOf(async()=>{}).constructor;
const action=name=>new AsyncFunction('github','context','core',fs.readFileSync(
  '.github/workflows/'+name+'.yml','utf8').split('          script: |\n')[1]);
const heal=action('self-heal'), alert=action('workflow-failure-alert');
function run(overrides={}){
  return {name:'Daily source refresh',id:10,workflow_id:1,head_branch:'main',
    event:'schedule',run_attempt:1,status:'completed',conclusion:'failure',
    created_at:new Date(Date.now()-4*3600000).toISOString(),...overrides};
}
const fail=name=>({conclusion:'failure',steps:[{name,conclusion:'failure'}]});
async function simulate(fn,runs,jobs=[fail('Install scraping dependencies')],fresh=runs,preview=false){
  const requests=[],notes=[],failures=[],summaries=[];
  const actions={listWorkflowRunsForRepo:'runs',listJobsForWorkflowRun:'jobs',
    listWorkflowRuns:async ({workflow_id})=>({data:{workflow_runs:fresh.filter(r=>r.workflow_id===workflow_id)
        .sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at))}}),
    reRunWorkflowFailedJobs:async r=>requests.push(r.run_id),
    listJobsForWorkflowRunDetail:async()=>({data:{jobs}})};
  const issues={listForRepo:async()=>({data:[]}),create:async x=>{notes.push(x.body);return {data:{number:1}}}};
  const core={info(){},setFailed(x){failures.push(x)},summary:{addRaw(text){summaries.push(text);return this},write(){}}};
  if(fn===alert)actions.listJobsForWorkflowRun=actions.listJobsForWorkflowRunDetail;
  await fn({rest:{actions,issues},paginate:async (api,args)=>{
    if(api==='runs') assert.equal(args.branch,'main');
    return api==='runs'?runs:jobs;
  }},{repo:{owner:'owner',repo:'repo'},eventName:preview?'workflow_dispatch':'schedule',payload:{inputs:{preview:String(preview)}}},core);
  return {requests,notes,failures,summaries};
}
test('delayed sweep still catches a transient failure after a skipped run',async()=>{
  const skipped=run({created_at:new Date().toISOString(),conclusion:'skipped'});
  assert.deepEqual((await simulate(heal,[run(),skipped])).requests,[10]);
});
test('new success or work in progress blocks stale recovery',async()=>{
  for(const entry of [{conclusion:'success'},{status:'in_progress',conclusion:null}]){
    const newer=run({...entry,created_at:new Date().toISOString()});
    assert.deepEqual((await simulate(heal,[run(),newer])).requests,[]);
  }
});
test('tests, missing steps, PRs, email and second attempts never retry',async()=>{
  for(const entry of [{event:'pull_request'},{run_attempt:2},{name:'Weekly verified newsletter'}])
    assert.deepEqual((await simulate(heal,[run(entry)])).requests,[]);
  for(const extra of [fail('Run tests'),{conclusion:'failure',steps:[]},{conclusion:'timed_out'}])
    assert.deepEqual((await simulate(heal,[run()],[fail('Install scraping dependencies'),extra])).requests,[]);
});
test('sweep budget is bounded',async()=>{
  const rows=[1,2,3].map(id=>run({id,workflow_id:id}));
  assert.equal((await simulate(heal,rows)).requests.length,2);
});
test('missing schedules are reported even when there are no failed runs',async()=>{
  const {notes}=await simulate(alert,[]);
  assert.match(notes[0],/No recent scheduled success: Daily source refresh/);
});
test('manual preview cannot mask failed live delivery',async()=>{
  const name='Weekly verified newsletter';
  const {notes}=await simulate(alert,[run({name}),run({name,event:'workflow_dispatch',
    conclusion:'success',created_at:new Date().toISOString()})]);
  assert.match(notes[0],/Unresolved critical workflows: \*\*1/);
});
test('a missed Monday cannot be covered by manual previews',async()=>{
  const saved=Date.now;
  try {
    Date.now=()=>Date.parse("2026-12-29T10:00:00Z");
    const name="Weekly verified newsletter";
    const {notes}=await simulate(alert,[run({name,conclusion:"success",event:"workflow_dispatch"})]);
    assert.match(notes[0],/No recent scheduled success: Weekly verified newsletter/);
  } finally { Date.now=saved; }
});
test('a concurrent recovery, missing attempt or newer run invalidates the retry',async()=>{
  for (const fresh of [[],[run({run_attempt:2})],[run({id:11})],[run({status:'queued'})],
    [run({conclusion:'success'})],[run({event:'push'})]]) {
    const result=await simulate(heal,[run()],undefined,fresh);
    assert.deepEqual(result.requests,[]);
    assert.match(result.summaries[0],/unconfirmed/);
  }
  assert.deepEqual((await simulate(heal,[run({run_attempt:undefined})])).requests,[]);
});
test('preview never reruns a job and later sweeps report second attempt outcomes',async()=>{
  const preview=await simulate(heal,[run()],undefined,undefined,true);
  assert.deepEqual(preview.requests,[]);
  assert.match(preview.summaries[0],/eligible in preview/);
  for(const conclusion of ['success','failure']){
    const outcome=await simulate(heal,[run({run_attempt:2,conclusion})]);
    assert.deepEqual(outcome.requests,[]);
    assert.ok(outcome.summaries[0].includes('attempt 2: '+conclusion));
  }
});
test('a successful manual self-heal preview cannot clear a scheduled incident',async()=>{
  const name='Self-heal failed automations';
  const {notes}=await simulate(alert,[run({name}),run({name,event:'workflow_dispatch',
    conclusion:'success',created_at:new Date().toISOString()})]);
  assert.match(notes[0],/Unresolved critical workflows: \*\*1/);
});
