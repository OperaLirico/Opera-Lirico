const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const origin='https://ops.test';
const worker=import('../ops-dashboard/worker.js').then(m=>m.default);
async function setup(){
  const data=new Map();
  const env={OPS_DASHBOARD_PASSWORD:crypto.randomUUID(), CONTENT_DRAFTS:{
    async get(k,type){return type==='json'?JSON.parse(data.get(k)??'null'):data.get(k)??null;},
    async put(k,v){data.set(k,v);}
  }};
  let cookie='';
  const call=async(path,body,from=origin,credentials=true)=> (await worker).fetch(new Request(origin+path,{
    method:body?'POST':'GET',headers:{Origin:from,'Content-Type':'application/json',Cookie:credentials?cookie:'','CF-Connecting-IP':'test'},
    body:body?JSON.stringify(body):undefined
  }),env);
  const auth=await call('/api/login',{password:env.OPS_DASHBOARD_PASSWORD});
  cookie=auth.headers.get('set-cookie').split(';')[0];
  const editor=async()=>await (await call('/api/home-editor')).json();
  const save=(content,action='publish',revision=null)=>call('/api/home-editor',{action,content,revision});
  const read=async()=>await (await call('/api/home',null,'https://operalab.art',false)).json();
  return {data,env,call,editor,save,read,content:(await editor()).defaults};
}
test('cover editor requires a session and same-origin writes, public route cannot save or read drafts',async()=>{
  const {call,content,data}=await setup();
  const login=await call('/home',null,origin,false);
  assert.match(await login.text(),/id="loginForm"/);
  const page=await call('/home');
  assert.match(page.headers.get('Cache-Control'),/no-store/);
  const html=await page.text();
  assert.match(html,/id="editor"/);
  new vm.Script(html.match(/<script>([\s\S]+?)<\/script>/)[1]);
  const body={action:'publish',content,revision:null};
  assert.equal((await call('/api/home-editor',null,origin,false)).status,401);
  assert.equal((await call('/api/home-editor',body,origin,false)).status,401);
  assert.equal((await call('/api/home-editor',body,'https://example.org')).status,403);
  assert.equal((await call('/api/home-editor')).headers.get('Access-Control-Allow-Origin'),null);
  assert.notEqual((await call('/api/home',body)).status,200);
  assert.equal(data.size,0);
});
test('draft, explicit publish, revision checks and previous edition are separate',async()=>{
  const {save,read,editor,content}=await setup();
  assert.equal(await read(),null);
  content.title='歌剧与声乐';
  const d=await (await save(content,'draft')).json();
  assert.equal((await editor()).draft.content.title,content.title);
  assert.equal(await read(),null);
  const a=await (await save(content)).json();
  assert.deepEqual(await read(),content);
  content.title='仅后台可见';
  assert.equal((await save(content,'draft',d.revision)).status,200);
  assert.equal((await read()).title,'歌剧与声乐');
  assert.equal((await save(content)).status,409);
  content.title='新版';
  assert.equal((await save(content,'publish',a.revision)).status,200);
  assert.equal((await read()).title,'新版');
  assert.deepEqual(Object.keys(await read()).sort(),['placeholder','slides','subtitle','title']);
  assert.equal((await editor()).previous.content.title,'歌剧与声乐');
});
test('rejects invalid images, oversized copy, unknown keys and unsafe promotions',async()=>{
  const {save,read,content}=await setup();
  const slide=content.slides[0];
  const until='2099-12-31T12:00:00Z',url='https://example.org/ad';
  for(const record of [
    {...content,slides:[]},{...content,slides:[slide,slide,slide,slide,slide]},
    {...content,title:' '},{...content,subtitle:'x'.repeat(37)},
    {...content,slides:[{...slide,ad:{url,until}}]},
    ...[{image:'https://example.org/a.jpg'},{image:'../test'},{image:'data:image/svg+xml;base64,YQ=='},
       {image:'data:image/jpeg;base64,SGVsbG8='},{focus:-1},{ad:{url,until:'2000-01-01T10:00:00Z'}},
       {ad:{url:'javascript:void(0)',until}},{ad:{url:'https://name:pass@example.org/',until}}]
       .map(changes=>({...content,slides:[slide,{...slide,...changes}]}))
  ])assert.equal((await save(record)).status,400);
  assert.equal(await read(),null);
  content.slides[1].ad={url,until};
  content.internal='private';
  assert.equal((await save(content)).status,200);
  assert.equal((await read()).internal,undefined);
  assert.deepEqual((await read()).slides[1].ad,{url,until});
});
test('expired ads and private state stay out of public responses',async()=>{
  const {data,env,content,call,save,read}=await setup();
  content.slides[0].ad={url:'https://example.org/',until:'2020-01-01T00:00:00Z'};
  data.set('cover:live',JSON.stringify({content,revision:'old'}));
  assert.equal((await read()).slides.length,2);
  assert.equal((await call('/api/home')).headers.get('Access-Control-Allow-Origin'),'*');
  env.CONTENT_DRAFTS=null;
  assert.equal((await save(content)).status,503);
  assert.equal((await call('/api/home')).status,503);
});
