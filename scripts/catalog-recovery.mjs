import {chromium} from 'playwright';
import {createServer} from 'node:http';
import fs from 'node:fs/promises';
import {extname, resolve, sep} from 'node:path';
import assert from 'node:assert/strict';

const types={'.html':'text/html;charset=utf-8','.js':'text/javascript','.json':'application/json','.css':'text/css','.svg':'image/svg+xml'};
let mode='online';
let stamps=null;
const server=createServer(async(req,res)=>{
  // Drop the connection for the page and the service worker alike. Browser
  // offline emulation does not cover worker fetches in every Chromium build.
  if(mode==='offline')return req.socket.destroy();
  const path=new URL(req.url,'http://localhost').pathname;
  const file=resolve('.'+(path==='/'?'/index.html':path));
  if(!file.startsWith(process.cwd()+sep)||path.startsWith('/.'))return res.writeHead(404).end();
  if(/\/data\/(opportunities|masterclasses)\.json$/.test(path)){
    if(mode==='error')return res.writeHead(503).end('failure');
    if(mode==='invalid')return res.writeHead(200).end('{"items":[]}');
  }
  if(mode==='schoolFailure'&&path.endsWith('/conservatori.json'))return res.writeHead(503).end('failure');
  if(mode==='manualFailure'&&path.endsWith('/conservatori_manual.json'))return res.writeHead(503).end('failure');
  try{
    let body=await fs.readFile(file);
    if(stamps && Object.hasOwn(stamps,path)){
      body=JSON.stringify({...JSON.parse(body),updated_at:stamps[path]});
    }
    res.writeHead(200,{'Content-Type':types[extname(file)]||'application/octet-stream'}).end(body);
  }catch{res.writeHead(404).end();}
});
await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
try{
  const page=await browser.newPage({timezoneId:'Asia/Shanghai'});
  const updated=page.locator('#boardUpdated');
  const base='http://127.0.0.1:'+server.address().port;
  page.setDefaultTimeout(12000);
  await page.goto(base);
  await page.evaluate(()=>navigator.serviceWorker.ready);
  await page.reload();
  await page.waitForSelector('.opportunity-card',{state:'attached'});
  const count=await page.locator('.opportunity-card').count();
  assert(count>0);
  await updated.waitFor({state:'visible'});
  await page.goto(base+'/masterclasses.html');
  await page.waitForSelector('.master-card',{state:'attached'});
  const courses=await page.locator('.master-card').count();
  for(mode of ['error','invalid']){
    await page.goto(base);
    await page.waitForSelector('#callDataStatus:not([hidden])',{state:'attached'});
    assert.match(await page.locator('#callDataStatus').textContent(),/上次保存/);
    assert.equal(await page.locator('.opportunity-card').count(),count);
    await page.waitForSelector('#courseDataStatus:not([hidden])',{state:'attached'});
    assert.equal(await updated.isVisible(),false);
    await page.goto(base+'/masterclasses.html');
    await page.waitForSelector('.master-card',{state:'attached'});
    assert.equal(await page.locator('.master-card').count(),courses);
    assert.equal(await page.getByText('以下为上次保存的课程',{exact:false}).count(),1);
  }
  for(mode of ['schoolFailure','manualFailure']){
    await page.goto(base);
    await page.waitForSelector('#diaryStatus:not([hidden])',{state:'attached'});
    assert.equal(await page.locator('#callDataStatus[hidden]').count(),1);
    assert.equal(await updated.isVisible(),false);
    assert.ok(await page.locator('.opportunity-card').count()>0);
  }
  mode='online';
  await page.reload();
  await page.waitForSelector('.opportunity-card',{state:'attached'});
  assert.equal(await page.locator('#callDataStatus[hidden]').count(),1);
  await updated.waitFor({state:'visible'});
  mode='offline';
  await page.reload();
  await page.waitForSelector('#diaryStatus:not([hidden])',{state:'attached'});
  assert.equal(await updated.isVisible(),false);
  assert.equal(await page.locator('.opportunity-card').count(),count);
  assert.match(await page.locator('#callDataStatus').innerText(),/上次保存/);
  assert.match(await page.locator('#courseDataStatus').innerText(),/上次保存/);
  mode='online';
  // Simulate content edits independently of the visitor clock and crawler runs.
  const calls='/data/opportunities.json', coursesFile='/data/masterclasses.json', schools='/data/conservatori_manual.json';
  stamps={[calls]:'2024-01-03T08:47:03Z',[coursesFile]:'2024-01-03T09:30:00+01:00',[schools]:'2023-12-01T10:00:00Z'};
  const refresh=async()=>page.evaluate(()=>window.loadBoard());
  await refresh();
  assert.equal(await updated.getAttribute('datetime'),'2024-01-03T08:47:03.000Z');
  assert.match(await updated.innerText(),/2024年1月3日 09:47 · 意大利时间/);
  stamps[coursesFile]='2024-07-14T22:04:59Z';
  await refresh();
  assert.match(await updated.innerText(),/2024年7月15日 00:04/);
  for(const stamp of [null,'2024-02-31T12:15:00Z','2024-11-18T02:11:44','2999-01-01T12:00:00Z']){
    stamps[schools]=stamp;
    await refresh();
    assert.equal(await updated.isVisible(),false);
    assert.equal(await updated.getAttribute('datetime'),null);
  }
  stamps[schools]='2024-11-18T02:11:44+01:00';
  await refresh();
  assert.match(await updated.innerText(),/2024年11月18日 02:11/);
  // The publisher only has a day for score additions. Do not invent a time,
  // or label a later quality check as an editorial change.
  await updated.evaluate(t=>{ t.dataset.scoreDay='2024-11-20'; t.dataset.reviewed='2024-11-20T14:00:00+01:00'; });
  await refresh();
  assert.equal(await updated.getAttribute('datetime'),'2024-11-20');
  assert.match(await updated.innerText(),/^更新于 2024年11月20日 · 意大利时间$/);
  await updated.evaluate(t=>{ t.dataset.reviewed='2024-11-20T23:12:00Z'; });
  await refresh();
  assert.match(await updated.innerText(),/^最近检查 2024年11月21日 00:12/);
  await updated.evaluate(t=>{ t.dataset.scoreDay='2999-01-01'; t.dataset.reviewed='2999-01-01T10:00:00Z'; });
  await refresh();
  assert.match(await updated.innerText(),/2024年11月18日 02:11/);
  console.log('Catalog recovery and update time passed',count,courses);
}finally{
  await browser.close();
  server.close();
}
