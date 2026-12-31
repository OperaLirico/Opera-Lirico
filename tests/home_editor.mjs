import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import worker from '../ops-dashboard/worker.js';

// The real login, editor, Worker and public UI, with ephemeral KV and no live writes.
export async function checkHomeEditor(browser, base) {
  const ops='https://opera-lirico-ops.wl19971007.workers.dev', site='https://operalab.art';
  const store=new Map();
  const env={OPS_DASHBOARD_PASSWORD:crypto.randomUUID(), CONTENT_DRAFTS:{
    async get(key,type){return type==='json'?JSON.parse(store.get(key)??'null'):store.get(key)??null;},
    async put(key,value){store.set(key,value);}
  }};
  const context=await browser.newContext({serviceWorkers:'block',reducedMotion:'reduce',timezoneId:'Europe/Rome'});
  const errors=[];
  context.on('page',page=>{
    page.setDefaultTimeout(9000);
    page.on('pageerror',err=>errors.push(err.message));
    page.on('dialog',dialog=>dialog.accept());
  });
  let unavailable=false;
  try {
    await context.route(/^https?:/,async route=>{
      const req=route.request(), url=new URL(req.url());
      if(url.origin===site){
        const res=await context.request.get(base+url.pathname);
        return route.fulfill({response:res,headers:{...res.headers(),'Access-Control-Allow-Origin':'*'}});
      }
      if(url.origin!==ops)return route.abort();
      if(url.pathname==='/api/data')return route.fulfill({json:{}});
      if(!['/api/login','/api/session','/home','/api/home','/api/home-editor','/'].includes(url.pathname))
        return route.fulfill({status:404,body:''});
      if(unavailable && url.pathname==='/api/home')return route.abort();
      const headers=await req.allHeaders();
      // WebKit can intercept the request before attaching the HttpOnly cookie.
      if(url.pathname!=='/api/home' && !headers.cookie)
        headers.cookie=(await context.cookies(url.href)).map(c=>c.name+'='+c.value).join('; ');
      const response=await worker.fetch(new Request(url,{method:req.method(),headers,body:req.postDataBuffer()||undefined}),env);
      return route.fulfill({status:response.status,headers:Object.fromEntries(response.headers),body:Buffer.from(await response.arrayBuffer())});
    });
    const page=await context.newPage();
    await page.goto(ops+'/home');
    await page.fill('#password',env.OPS_DASHBOARD_PASSWORD);
    await page.click('#loginForm button');
    await page.waitForSelector('#title');
    for(const width of [320,390,768,1280]){
      await page.setViewportSize({width,height:840});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'editor overflow at '+width);
    }
    await page.click('#recrop');
    await page.waitForSelector('#crop');
    await page.click('#cancel');
    await page.click('#slides .add');
    await page.setInputFiles('#file',fileURLToPath(new URL('../assets/arena.webp',import.meta.url)));
    await page.waitForSelector('#crop');
    await page.fill('#zoom','120');
    await page.click('#use');
    await page.fill('#name','测试剧场');
    await page.fill('#slideTitle','舞台与琴房');
    await page.fill('#slideSub','本周试镜');
    await page.fill('#focus','65');
    for(let i=0;i<3;i++)await page.click('#left');
    await page.fill('#title','歌剧与声乐');
    await page.fill('#placeholder','搜索学院与课程');
    const submit=async selector=>{
      const done=page.waitForResponse(r=>r.url()===ops+'/api/home-editor'&&r.request().method()==='POST');
      await page.click(selector);
      assert.equal((await done).status(),200);
      await page.waitForFunction(()=>!document.querySelector('#save').disabled);
    };
    await submit('#save');
    assert(store.has('cover:draft')&&!store.has('cover:live'));
    await page.reload();
    await page.waitForSelector('#title');
    assert.equal(await page.inputValue('#focus'),'65');
    await submit('#publish');
    const home=await context.newPage();
    await home.goto(site+'/');
    await home.waitForSelector('.stage-pick:visible');
    assert.equal(await home.innerText('#home-title'),'舞台与琴房');
    assert.equal(await home.locator('.stage.is-current').evaluate(x=>x.naturalWidth),1920);
    await home.waitForFunction(()=>window.Opera?.catalog?.size>0);
    await home.locator('#board [data-subject="piano"]').click();
    assert.equal(await home.getAttribute('#query','placeholder'),'搜索学院与课程');
    await home.locator('#board [data-subject=""]').click();
    await home.fill('#query','米兰');
    assert.equal(await home.innerText('#issueSummary'),'本周试镜');
    await home.locator('.stage-pick').nth(1).click();
    assert.equal(await home.innerText('#home-title'),'歌剧与声乐');
    assert.equal(await home.inputValue('#query'),'米兰');
    assert.equal(await home.innerText('#issueSummary'),await home.getAttribute('#issueSummary','data-automatic'));
    await page.click('#remove');
    await page.check('#sponsor');
    await page.fill('#url','https://example.org/program');
    await page.fill('#until','2099-12-01T10:00');
    await submit('#publish');
    await home.reload();
    await home.waitForSelector('.stage-partner:visible');
    assert.equal(await home.getAttribute('.stage-partner','href'),'https://example.org/program');
    await page.selectOption('#source','previous');
    await submit('#publish');
    await home.reload();
    await home.waitForSelector('.stage-pick:visible');
    assert.equal(await home.innerText('#home-title'),'舞台与琴房');
    assert(await home.locator('.stage-partner').isHidden());
    unavailable=true;
    await home.reload();
    await home.locator('.stage-pick:visible').nth(2).waitFor();
    assert.equal(await home.innerText('#home-title'),'意大利古典音乐机会');
    assert.deepEqual(errors,[]);
  } finally {
    // Finish local response handlers before disposing their request context.
    try { await context.unrouteAll({behavior:"wait"}); } finally { await context.close(); }
  }
}
