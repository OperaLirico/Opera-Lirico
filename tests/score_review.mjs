// Run separately on a newly exported private workbook. No network or writes to project data.
import {chromium} from "playwright";
import {strict as assert} from "node:assert";
import {readFileSync} from "node:fs";
const url="https://localhost/score-review";
const workbook=readFileSync(process.argv[2]);
const source=JSON.parse(readFileSync(".github/study/annotations.json"));
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
try{
  for(const width of [320,390,1280]){
    const page=await browser.newPage({viewport:{width,height:844},offline:true});
    const errors=[];
    page.setDefaultTimeout(5000);
    page.on("pageerror",e=>errors.push(e.message));
    await page.route(url,route=>route.fulfill({contentType:"text/html; charset=utf-8",body:workbook}));
    page.on("request",r=>{if(r.url()!==url && /^https?:/.test(r.url()))errors.push(r.url())});
    await page.goto(url);
    const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1);
    assert(await fits());
    const pieces=page.locator(".piece button");
    assert.equal(await pieces.count(),source.editions.length);
    let count=0;
    for(const [i,e] of source.editions.entries()){
      await pieces.nth(i).click();
      const dlg=page.locator("dialog");
      for(let pos=1;pos<=e.pages.length;pos++){
        if(pos>1)await dlg.locator('[aria-label="下一页"]').click();
        await dlg.locator('img[alt*="第 '+pos+' 页"]').waitFor();
        const forms=dlg.locator(".review-form");
        const expected=e.terms.filter(m=>m.at[0]===pos).length+
          e.phrases.filter(r=>r.at.some(a=>a[0]===pos)).length;
        assert.equal(await forms.count(),expected);
        assert(await dlg.evaluate(n=>n.scrollWidth<=n.clientWidth+1&&n.querySelector("img").naturalWidth>0));
        count+=expected;
        if(!i&&pos===1){
          await forms.first().locator("select").selectOption("有疑问");
          await forms.first().locator("textarea").fill("仅测试，不作审批");
          await dlg.locator(".study-locations button").first().click();
          await dlg.locator("input[name=terms]").uncheck();
          await dlg.locator("input[name=terms]").check();
          assert.equal(await forms.first().locator("textarea").inputValue(),"仅测试，不作审批");
        }
      }
      await page.keyboard.press("Escape");
      await dlg.waitFor({state:"detached"});
    }
    await page.locator("summary").click();
    assert.equal(await page.locator("#dictionary .review-form").count(),Object.keys(source.terms).length);
    assert(await fits());
    const download=page.waitForEvent("download");
    await page.locator("#save").click();
    const raw=readFileSync(await (await download).path());
    const data=JSON.parse(raw);
    assert.equal(data.entries.length,1);
    assert.equal(data.entries[0][1].choice,"有疑问");
    assert(!raw.includes("PASS"));
    await page.reload();
    const file=page.locator("#file");
    const upload=buffer=>file.setInputFiles({name:"notes.json",mimeType:"application/json",buffer});
    await upload(Buffer.from(JSON.stringify({...data,revision:"different"})));
    await page.getByText(/版本不一致/).waitFor();
    await upload(raw);
    await page.getByText(/已载入 1 条/).waitFor();
    await pieces.first().click();
    await page.locator("dialog textarea").first().waitFor();
    assert.equal(await page.locator("dialog textarea").first().inputValue(),"仅测试，不作审批");
    assert.deepEqual(errors,[]);
    console.log(width+"px",source.editions.length+" editions",count+" visible controls including repeated pages. Offline, export, stale rejection and reload passed.");
    await page.close();
  }
}finally{await browser.close()}
