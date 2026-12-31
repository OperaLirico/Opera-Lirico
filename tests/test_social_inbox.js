const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const worker=import('../ops-dashboard/worker.js').then(m=>m.default);
const site='https://operalirico.github.io', origin='https://ops.test';
const post='/api/social/tips', inbox='/api/social/inbox';
async function sandbox(){
  const data=new Map(), lifetime=new Map();
  const env={OPS_DASHBOARD_PASSWORD:'x'.repeat(48),CONTENT_DRAFTS:{
    async put(key,value,expires){data.set(key,value);lifetime.set(key,expires);},
    async get(key,type){if(Array.isArray(key))return new Map(key.map(k=>[k,JSON.parse(data.get(k))]));const v=data.get(key)||null;return type==='json'?JSON.parse(v):v;},
    async list({prefix}){return {keys:[...data.keys()].filter(k=>k.startsWith(prefix)).map(name=>({name})),list_complete:true};},
    async delete(key){data.delete(key);}
  }};
  const call=async(path,method='GET',body,from=origin,cookie='')=>{
    const req=new Request(origin+path,{method,headers:{Origin:from,'Content-Type':'application/json',Cookie:cookie,
      'CF-Connecting-IP':String(Math.random())},body:body?JSON.stringify(body):undefined});
    return (await worker).fetch(req,env);
  };
  const cookie=(await call('/api/login','POST',{password:env.OPS_DASHBOARD_PASSWORD})).headers.get('set-cookie').split(';')[0];
  return {data,lifetime,call,cookie};
}
test('public route checks consent, rejects non-platform URLs and blocks private reads',async()=>{
  const {call,data}=await sandbox();
  const page=await (await call('/')).text();
  new vm.Script(page.match(/<script>([\s\S]+?)<\/script>/)[1]);
  assert.equal((await call(inbox)).status,401);
  assert.equal((await call(inbox+'/'+'0'.repeat(64))).status,401);
  assert.equal((await call(post,'OPTIONS',null,site)).headers.get('access-control-allow-origin'),site);
  assert.equal((await call(post,'POST',{text:'Audizioni 2027',consent:true},origin)).status,403);
  assert.equal((await call(post,'POST',{text:'Audizioni 2027'},site)).status,400);
  for(const url of ['https://facebook.com.invalid/p/q','https://user@instagram.com/p/q','http://facebook.com/p/q',
    'https://facebook.com/l.php?u=some','javascript:alert(1)']){
    assert.equal((await call(post,'POST',{url,consent:true},site)).status,400);
  }
  assert.equal((await call(post,'POST',{poster:'abcd',consent:true},site)).status,400);
  assert.equal((await call(post,'POST',{text:'x'.repeat(3001),consent:true},site)).status,400);
  assert.equal(data.size,0);
});
test('private tips deduplicate tracking parameters, keep fixed expiry and discard recognized images',async()=>{
  const {call,data,lifetime,cookie}=await sandbox();
  const url='https://www.facebook.com/story.php?story_fbid=123&id=4';
  for(const suffix of ['&fbclid=extra','&utm_source=test']){
    const r=await call(post,'POST',{url:url+suffix,consent:true,poster:'/9j/2Q==',text:'Canto lirico'},site);
    assert.deepEqual(await r.json(),{ok:true});
  }
  assert.equal(data.size,2);
  const items=(await (await call(inbox,'GET',null,origin,cookie)).json()).items;
  assert.equal(items.length,1);
  const [record]=items, id=record.id, path=inbox+'/'+id;
  assert.equal(record.url,'https://facebook.com/story.php?story_fbid=123&id=4');
  assert.equal(record.poster,undefined);
  assert.equal(lifetime.get('poster:'+id).expirationTtl,7*86400);
  assert.equal(lifetime.get('tip:'+id).expirationTtl,30*86400);
  assert.equal((await call(path,'DELETE',null,site,cookie)).status,403);
  assert.equal((await call(path,'PATCH',{analysis:{publication_status:'published'}},origin,cookie)).status,400);
  const update={analysis:{status:'unmatched',publication_status:'not_publishable'},ocr:'Audizioni'};
  assert.equal((await call(path,'PATCH',update,origin,cookie)).status,200);
  assert.equal(data.has('poster:'+id),false);
  assert.equal(lifetime.get('tip:'+id).expiration,Math.floor(Date.parse(record.created)/1000)+30*86400);
  assert.equal((await call(path,'DELETE',null,origin,cookie)).status,200);
  assert.equal(data.size,0);
});
test('separate the registration link on untouched drafts and preserve editorial decisions',async()=>{
  const {call,data,cookie}=await sandbox();
  const api='/api/content/drafts';
  const registration='https://forms.gle/signup',notice='https://organizer.example/call';
  const previous={id:'legacy',source_url:registration,title:'Trial',caption:'test\n- 官方链接：'+registration,
    category:'音乐机会',image_base64:'YWJj'};
  const updated={...previous,source_url:notice,application_url:registration,
    caption:'test\n- 官方链接：'+notice+'\n- 报名入口：'+registration};
  const upload=async payload=>(await call(api,'POST',payload,origin,cookie)).json();
  assert.ok((await upload(previous)).ok);
  assert.ok((await upload(updated)).refreshed);
  const migrated=JSON.parse(data.get('draft:legacy'));
  assert.equal(migrated.source_url,notice);
  assert.equal(migrated.application_url,registration);
  assert.ok((await upload(updated)).skipped);
  assert.equal((await call(api,'POST',{...updated,application_url:'javascript:alert()'},origin,cookie)).status,400);
  const patch=async (id,body)=>(await call(api+'/'+id,'PATCH',body,origin,cookie)).json();
  for(const status of ['approved','needs_changes','pending_review','published']){
    await upload({...previous,id:status});
    await patch(status,{caption:'editor changes',status});
    assert.ok((await upload({...updated,id:status})).skipped);
    assert.equal(JSON.parse(data.get('draft:'+status)).caption,'editor changes');
  }
  assert.ok((await patch('approved',{status:'archived',review:{auto:true}})).skipped);
  assert.ok((await patch('legacy',{status:'approved',review:{auto:true},expected_updated_at:'stale'})).skipped);
  const archived=await patch('legacy',{status:'archived',review:{auto:true},expected_updated_at:migrated.updated_at});
  assert.equal(archived.status,'archived');
});
test('upgrade a generated draft that predated date-only deadlines, never overwrite a different date',async()=>{
  const {call,data,cookie}=await sandbox();
  const api='/api/content/drafts';
  const registration='https://forms.gle/registration',notice='https://organizer.example/call.pdf';
  const submit=async body=>(await call(api,'POST',body,origin,cookie)).json();
  const cutoff='- 申请截止：2027-01-09（意大利当地时间）\n';
  const facts='- 报名费用：€25\n- 官方来源：Teatro\n';
  for(const [id,prefix] of [['no_date',''],['other_date',cutoff.replace('09','08')],['changed','editor\n']]){
    const record={id,source_url:registration,title:'Trial',caption:prefix+facts+'- 官方链接：'+registration,
      category:'音乐机会',image_base64:'YWJj'};
    assert.ok((await submit(record)).ok);
    const upgraded={...record,source_url:notice,application_url:registration,
      caption:cutoff+facts+'- 官方链接：'+notice+'\n- 报名入口：'+registration};
    const result=await submit(upgraded);
    const stored=JSON.parse(data.get('draft:'+id));
    if(id==='no_date'){
      assert.ok(result.refreshed);
      assert.equal(stored.caption,upgraded.caption);
    }else{
      assert.ok(result.skipped);
      assert.equal(stored.caption,record.caption);
    }
  }
});
test('a later official check can supersede an earlier generated timestamp only',async()=>{
  const {call,data,cookie}=await sandbox();
  const api='/api/content/drafts';
  const registration='https://forms.gle/registration',notice='https://organizer.example/call.pdf';
  const submit=async body=>(await call(api,'POST',body,origin,cookie)).json();
  const cutoff='- 申请截止：2027-01-09（意大利当地时间）\n';
  const facts='- 报名费用：€25\n- 官方来源：Teatro\n';
  const stamp='\n- 最近核验：2026-12-14T20:06:56+01:00\n';
  for(const [id,oldStamp] of [['earlier',stamp.replace('20:06','16:00')],['later',stamp.replace('20:06','21:00')],
                             ['edited',stamp.replace('20:06','16:00')+'personal notes']]){
    const record={id,source_url:registration,title:'Trial',caption:facts+'- 官方链接：'+registration+oldStamp,
      category:'音乐机会',image_base64:'YWJj'};
    await submit(record);
    const upgraded={...record,source_url:notice,application_url:registration,
      caption:cutoff+facts+'- 官方链接：'+notice+'\n- 报名入口：'+registration+stamp};
    const result=await submit(upgraded);
    const stored=JSON.parse(data.get('draft:'+id));
    assert.equal(!!result.refreshed,id==='earlier');
    assert.equal(stored.caption,id==='earlier'?upgraded.caption:record.caption);
  }
});

test('public CORS accepts both production hosts but not impostors or private reads',async()=>{
  const {call}=await sandbox();
  for(const path of [post,'/api/subscribe']){
    for(const from of [site,'https://operalab.art']){
      const res=await call(path,'OPTIONS',null,from);
      assert.equal(res.status,204);
      assert.equal(res.headers.get('access-control-allow-origin'),from);
      assert.equal((await call(inbox,'GET',null,from)).status,401);
    }
    for(const from of ['http://operalab.art','https://operalab.art.example.net','https://extra.operalab.art']){
      assert.equal((await call(path,'OPTIONS',null,from)).status,403);
    }
  }
});
test('anonymous feedback is private, editable and expiring without a subscription',async()=>{
  const {call,data,cookie,lifetime}=await sandbox();
  const api='/api/market/', path=api+'feedback';
  const input={consent:true,kind:'信息错误',subject:'piano',problem:'核实钢琴日期',email:'discard'};
  assert.equal((await call(path,'POST',input)).status,403);
  assert.equal((await call(api+'report')).status,401);
  assert.equal((await call(path,'OPTIONS',null,site)).status,200);
  for(const bad of [{consent:false},{subject:'invalid'},{problem:'email@example.org'},{problem:'x'.repeat(361)}])
    assert.equal((await call(path,'POST',{...input,...bad},site)).status,400);
  assert.equal((await call(path,'POST',input,site)).status,200);
  const [key]=data.keys();
  assert.equal(lifetime.get(key).expirationTtl,2592000);
  assert.ok(!data.get(key).includes('discard'));
  const r=await (await call(api+'report','GET',null,origin,cookie)).json();
  const row=r.needs.rows[0], update=api+'need/'+row.id;
  assert.equal((await call(update,'POST',{...row,status:'核查中'},origin,cookie)).status,200);
  assert.equal(JSON.parse(data.get(key)).status,'核查中');
  assert.equal((await call(update,'DELETE',null,site,cookie)).status,403);
  assert.equal((await call(update,'DELETE',null,origin,cookie)).status,200);
  assert.equal(data.size,0);
});
test('opt-in counters and daily snapshots never imply a zero baseline',async()=>{
  const {call,data,cookie}=await sandbox();
  const api='/api/market/';
  assert.equal((await call(api+'event','POST',{consent:true,event:'a@b.eu'},site)).status,400);
  assert.equal((await call(api+'event','POST',{consent:true,event:'apply',id:'discard'},site)).status,200);
  assert.deepEqual([...data.values()],['1']);
  const payload={quality:{},partners:[],ids:['a'],drafts:{}};
  assert.equal((await call(api+'snapshot','POST',payload,site,cookie)).status,403);
  assert.equal((await call(api+'snapshot','POST',payload,origin,cookie)).status,200);
  const {stats}=JSON.parse(data.get('market:latest'));
  assert.equal(stats.usage.visits,null);
  assert.equal(stats.added,null);
  const {measures}=await import('../ops-dashboard/market.mjs');
  const metrics=measures(['measure:2027-01-01:new:a','measure:2027-01-08:d7:b'],true,'2027-01-09');
  assert.deepEqual(metrics.d7,[1,1]);
  assert.equal(metrics.d30,null);
  assert.equal(measures([],false,'2027-01-09'),null);
  const page=await (await call('/market','GET',null,origin,cookie)).text();
  new vm.Script(page.match(/<script>([\s\S]+?)<\/script>/)[1]);
});
