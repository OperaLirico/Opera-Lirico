// Run separately on a newly exported private workbook. No network or writes to project data.
import {chromium} from "playwright";
import {strict as assert} from "node:assert";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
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
        const colors=await dlg.locator(".study-heading small").evaluate(n=>[getComputedStyle(n).color,getComputedStyle(n.parentElement).color]);
        assert.equal(colors[0],colors[1],"Review status should inherit the light heading color");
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
    await page.locator("#vocabulary").click();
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
    const oldBook={...source,editions:source.editions.filter(e=>!e.originalOnly||e.questions?.length)};
    const legacy=createHash("sha256").update(JSON.stringify(oldBook,null,2)+"\n").digest("hex");
    await upload(Buffer.from(JSON.stringify({...data,revision:legacy})));
    await page.getByText(/已载入 1 条/).waitFor();
    await upload(raw);
    await page.getByText(/已载入 1 条/).waitFor();
    const compare=buffer=>page.locator("#peer").setInputFiles({name:"peer.json",mimeType:"application/json",buffer});
    const note=(choice,text)=>({choice,note:text});
    const key=data.entries[0][0], word="word/"+Object.keys(source.terms)[0];
    const other=entries=>Buffer.from(JSON.stringify({revision:data.revision,entries}));
    await compare(raw);
    const report=page.locator("#comparison");
    await report.getByText(/记录完全相同/).waitFor();
    await compare(other([[key,note("需更正","<img src=x>")],[word,note("有疑问","参考资料")]]));
    await report.getByText(/意见不同 1 项/).waitFor();
    const output=await report.innerText();
    for(const text of ["仅一份记录 1 项", "第 1 页", "<img src=x>", "参考资料"])assert(output.includes(text));
    assert.equal(await report.locator("img").count(),0);
    assert(await fits());
    await report.getByText("定位原谱",{exact:true}).click();
    const focused=page.locator("dialog .review-form:has(select:focus)");
    await focused.waitFor();
    assert.equal(await focused.getAttribute("data-key"),key);
    assert.equal(await page.locator("dialog .study-locations button[aria-current]").count(),1);
    assert.equal(await page.locator("dialog .study-credit button").count(),0);
    await page.keyboard.press("Escape");
    await page.locator("dialog").waitFor({state:"detached"});
    await report.getByText("返回原条目").click();
    assert.equal(await page.locator("#dictionary .review-form:has(select:focus)").getAttribute("data-key"),word);
    const later=source.editions.find(e=>e.phrases.some(p=>p.at[0][0]>1));
    const offset=later.phrases.findIndex(p=>p.at[0][0]>1);
    const laterKey=later.id+"/phrases/"+offset;
    await compare(other([[laterKey,note("有疑问","定位测试")]]));
    await report.getByText("定位原谱",{exact:true}).last().click();
    await focused.waitFor();
    assert.equal(await focused.getAttribute("data-key"),laterKey);
    await page.locator('dialog img[alt*="第 '+later.phrases[offset].at[0][0]+' 页"]').waitFor();
    await page.keyboard.press("Escape");
    await page.locator("dialog").waitFor({state:"detached"});
    console.log(width+"px targeted term, dictionary and later-page phrase passed");
    for(const bad of [raw.toString().replace(data.revision,"stale"),other([data.entries[0],data.entries[0]]),
        other([[key,note("PASS","")]]),other([[word,note("待核对"," ")]]),other([[word,note("有疑问","注"),"extra"]])]){
      await compare(Buffer.from(bad));
      await page.getByText(/无法对照/).waitFor();
      assert.equal(await report.innerText(),"");
    }
    const original=page.waitForEvent("download");
    await page.locator("#save").click();
    assert.deepEqual(readFileSync(await (await original).path()),raw);
    await pieces.first().click();
    await page.locator("dialog textarea").first().waitFor();
    assert.equal(await page.locator("dialog textarea").first().inputValue(),"仅测试，不作审批");
    await page.keyboard.press("Escape");
    await page.locator("dialog").waitFor({state:"detached"});
    await page.locator("#issue-count").click();
    const flags=page.locator("#questions .review-form");
    assert.equal(await flags.count(),source.editions.reduce((n,e)=>n+(e.questions||[]).length,0)
      +Object.keys(source.editionQuestions).length);
    const first=flags.first();
    await first.locator("select").selectOption("提供依据");
    await page.locator("#save").click();
    await page.getByText(/请补充版本或印本依据/).waitFor();
    await first.locator("textarea").fill("校阅测试，仅验证保存流程");
    const saved=page.waitForEvent("download");
    await page.locator("#save").click();
    const pending=readFileSync(await (await saved).path());
    const rows=JSON.parse(pending).entries;
    assert.equal(rows.length,2);
    assert.match(rows[1][0],/^issue\/[a-f0-9]{64}\/0$/);
    await page.reload();
    await upload(Buffer.from(JSON.stringify({revision:legacy,entries:rows})));
    await page.getByText(/版本不一致/).waitFor();
    await upload(pending);
    await page.getByText(/已载入 2 条/).waitFor();
    await page.locator("#issue-count").click();
    assert.equal(await first.locator("textarea").inputValue(),"校阅测试，仅验证保存流程");
    await compare(raw);
    await report.getByText(/仅一份记录 1 项/).waitFor();
    assert((await report.innerText()).includes("校阅测试"));
    assert(await fits());
    const crops=page.locator("#samples article");
    const groups=await crops.count();
    if(groups){
      await page.locator("#sample-count").click();
      assert(await crops.locator("img").evaluateAll(nodes=>nodes.every(n=>n.naturalWidth===920&&n.naturalHeight===230)));
      const card=crops.first();
      const reveal=card.locator("button");
      assert.equal(await reveal.getAttribute("aria-expanded"),"false");
      await reveal.click();
      assert.equal(await reveal.getAttribute("aria-expanded"),"true");
      assert(await card.locator("strong").first().isVisible());
      if(process.env.SAMPLE_CAPTURE&&width===390)
        await card.screenshot({path:process.env.SAMPLE_CAPTURE});
      await card.locator("select").selectOption("提供依据");
      await page.locator("#save").click();
      await page.getByText(/请补充版本或印本依据/).waitFor();
      await card.locator("textarea").fill("仅测试版次绑定");
      const downloadSample=page.waitForEvent("download");
      await page.locator("#save").click();
      const withSample=readFileSync(await (await downloadSample).path());
      const sample=JSON.parse(withSample);
      const pointer=sample.entries[2];
      assert.match(pointer[0],/^sample\/[0-9a-f]{64}$/);
      await page.reload();
      pointer[0]="sample/"+"0".repeat(64);
      await upload(Buffer.from(JSON.stringify(sample)));
      await page.getByText(/版本不一致/).waitFor();
      await upload(withSample);
      await page.getByText(/已载入 3 条/).waitFor();
      await compare(pending);
      await report.getByText(/仅一份记录 1 项/).waitFor();
      assert((await report.innerText()).includes("仅测试版次绑定"));
      assert(await fits());
      await report.locator("article").filter({hasText:"仅测试版次绑定"}).getByText("返回原条目").click();
      assert.equal(await card.locator("select:focus").count(),1);
      console.log(width+"px",groups+" source crops, concealed answers, bound export, reload and comparison passed");
    }
    assert.deepEqual(errors,[]);
    console.log(width+"px",source.editions.length+" editions",count+" visible controls including repeated pages. Offline, export, comparison, stale rejection and reload passed.");
    await page.close();
  }
}finally{await browser.close()}
