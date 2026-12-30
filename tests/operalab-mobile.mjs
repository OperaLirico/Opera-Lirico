import {chromium} from 'playwright';
import fs from 'node:fs';
import assert from 'node:assert/strict';
// Run against the same checkout served on loopback. Never follow external links.
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
try {
  const cases=JSON.parse(fs.readFileSync('tests/operalab-bench.json')).filter(c=>c.id.startsWith('C'));
  const records=JSON.parse(fs.readFileSync('data/opportunities.json')).items;
  for(const width of [320,390]){
    const page=await browser.newPage({viewport:{width,height:820},serviceWorkers:'block',timezoneId:'Asia/Shanghai'});
    page.setDefaultTimeout(12000);
    await page.clock.setFixedTime(new Date(Math.max(Date.parse('2026-12-22T18:00:00+01:00'),...records.map(r=>Date.parse(r.last_verified_at||r.checked_at)))));
    let release;
    const hold=new Promise(resolve=>release=resolve);
    await page.route('**/*',async r=>{
      const u=new URL(r.request().url());
      if(u.hostname!=='127.0.0.1')return r.abort();
      if(u.pathname.endsWith('/opportunities.json'))await hold;
      return r.continue();
    });
    const cards=page.locator('#opportunities .opportunity-card[id^="record-call:"]');
    await page.goto('http://127.0.0.1:4173/index.html',{waitUntil:'domcontentloaded'});
    const early=await cards.count();
    await page.waitForLoadState('load');
    const loaded=await cards.count();
    assert.equal(loaded,0,"unexpected preloaded data");
    release();
    await page.locator('.tile[data-open="open-calls"]').click();
    await cards.first().waitFor();
    assert.equal(cases.length,10);
    console.log({width,early,loaded,ready:await cards.count()});
    for(const c of cases){
      const x=records.find(r=>r.announcement_url===c.url&&r.publication_status==='published');
      assert(x,c.id+' source unavailable in this edition');
      const card=page.locator('[id="record-call:'+x.id+'"]');
      await card.waitFor();
      const bounds=await card.boundingBox();
      assert(bounds.x>=-1 && bounds.x+bounds.width<=width+1,c.id);
      await card.locator('details.requirements summary').click();
      await card.locator('details.opportunity-evidence summary').click();
      assert(await card.locator('details.opportunity-evidence a:visible').count(),c.id);
      const hrefs=await card.locator('a').evaluateAll(as=>as.map(a=>a.href));
      assert(hrefs.includes(c.url),c.id);
      if(x.official_pdf_url)assert(hrefs.includes(x.official_pdf_url),c.id);
      const label=await card.locator('.deadline').innerText();
      if(x.deadline_conflict)assert(label.includes('不一致'),c.id);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),c.id);
      console.log(c.id,x.id,label.slice(0,32));
    }
    await page.close();
  }
}finally{await browser.close()}
