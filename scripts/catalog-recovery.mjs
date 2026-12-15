import {chromium} from 'playwright';
import {createServer} from 'node:http';
import fs from 'node:fs/promises';
import {extname, resolve, sep} from 'node:path';
import assert from 'node:assert/strict';

const types={'.html':'text/html;charset=utf-8','.js':'text/javascript','.json':'application/json','.css':'text/css','.svg':'image/svg+xml'};
let mode='online';
const server=createServer(async(req,res)=>{
  const path=new URL(req.url,'http://localhost').pathname;
  const file=resolve('.'+(path==='/'?'/index.html':path));
  if(!file.startsWith(process.cwd()+sep)||path.startsWith('/.'))return res.writeHead(404).end();
  if(/\/data\/(opportunities|masterclasses)\.json$/.test(path)){
    if(mode==='error')return res.writeHead(503).end('failure');
    if(mode==='invalid')return res.writeHead(200).end('{"items":[]}');
  }
  if(mode==='schoolFailure'&&path.endsWith('/conservatori.json'))return res.writeHead(503).end('failure');
  try{
    const body=await fs.readFile(file);
    res.writeHead(200,{'Content-Type':types[extname(file)]||'application/octet-stream'}).end(body);
  }catch{res.writeHead(404).end();}
});
await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
const browser=await chromium.launch();
try{
  const page=await browser.newPage();
  const base='http://127.0.0.1:'+server.address().port;
  page.setDefaultTimeout(12000);
  await page.goto(base);
  await page.evaluate(()=>navigator.serviceWorker.ready);
  await page.reload();
  await page.waitForSelector('.opportunity-card',{state:'attached'});
  const count=await page.locator('.opportunity-card').count();
  assert(count>0);
  await page.goto(base+'/masterclasses.html');
  await page.waitForSelector('.master-card',{state:'attached'});
  const courses=await page.locator('.master-card').count();
  for(mode of ['error','invalid']){
    await page.goto(base);
    await page.waitForSelector('#callDataStatus:not([hidden])',{state:'attached'});
    assert.match(await page.locator('#callDataStatus').textContent(),/上次保存/);
    assert.equal(await page.locator('.opportunity-card').count(),count);
    await page.goto(base+'/masterclasses.html');
    await page.waitForSelector('.master-card',{state:'attached'});
    assert.equal(await page.locator('.master-card').count(),courses);
    assert.equal(await page.getByText('以下为上次保存的课程',{exact:false}).count(),1);
  }
  mode='schoolFailure';
  await page.goto(base);
  await page.waitForSelector('.opportunity-card',{state:'attached'});
  assert.equal(await page.locator('#callDataStatus[hidden]').count(),1);
  mode='online';
  await page.reload();
  await page.waitForSelector('.opportunity-card',{state:'attached'});
  assert.equal(await page.locator('#callDataStatus[hidden]').count(),1);
  console.log('Catalog recovery passed',count,courses);
}finally{
  await browser.close();
  server.close();
}
