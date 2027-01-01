import { chromium } from "playwright";
import fs from "node:fs";
import axe from "axe-core";
import { checkHomeEditor } from "../tests/home_editor.mjs";

const base = (process.argv[2] || "http://127.0.0.1:4173").replace(/\/$/, "");
const pages = [
  "index.html",
  "masterclasses.html",
  "voice-anatomy.html",
  "larynx-mechanism.html",
  "voice-lab.html",
  "study/lagrima/index.html",
];
const viewports = [
  { width: 1440, height: 900 },
  { width: 1024, height: 768 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
  { width: 320, height: 720 },
];

const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.CHROMIUM_PATH || undefined,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
fs.mkdirSync("artifacts", { recursive: true });
const failures = [];
const pageErrors = [];

// Keep publishing tests entirely inside an isolated browser and temporary KV.
try {
  await checkHomeEditor(browser,base);
  console.log("Cover editor, private draft, public rendering and rollback passed.");
} catch (error) {
  failures.push("Home editor: "+error.message);
}

for (const path of pages) {
  for (const viewport of viewports) {
    const page = await browser.newPage({ viewport });
    page.setDefaultTimeout(7000);
    page.on("pageerror", (error) => pageErrors.push(`${path}: ${error.message}`));

    try {
      const response = await page.goto(`${base}/${path}`, {
        waitUntil: "domcontentloaded",
        timeout: 45000,
      });
      if (!response || !response.ok()) {
        failures.push(`${path} [${viewport.width}]: HTTP ${response?.status() ?? "no response"}`);
      }
      await page.waitForTimeout(500);

      if ([1440,390].includes(viewport.width) && path !== "masterclasses.html") {
        await page.evaluate(()=>document.fonts.ready);
        await page.screenshot({path:"artifacts/"+path.split(".")[0].replaceAll("/", "-")+"-"+viewport.width+".png",animations:"disabled"});
      }
      const result = await page.evaluate(() => {
        const width = window.innerWidth;
        const rootWidth = Math.max(
          document.documentElement?.scrollWidth || 0,
          document.body?.scrollWidth || 0
        );
        const frameEdges = [...document.querySelectorAll("header, main, footer")]
          .filter((element) => {
            const style = getComputedStyle(element);
            return style.display !== "none" && style.visibility !== "hidden";
          })
          .map((element) => {
            const rect = element.getBoundingClientRect();
            return {
              element: element.tagName.toLowerCase() + (element.id ? "#" + element.id : ""),
              left: Math.round(rect.left),
              right: Math.round(rect.right),
            };
          })
          .filter((rect) => rect.left < -2 || rect.right > width + 2);
        const missingAnchors = [...document.querySelectorAll('a[href^="#"]')]
          .map((link) => link.getAttribute("href"))
          .filter((href) => href && href.length > 1)
          .filter((href) => {
            try {
              const hash = decodeURIComponent(href.slice(1));
              const route = hash.match(/^(open-calls|conservatori|opera-academies)\/((?:school|call):[^/]+)$/);
              if (route) {
                const id = route[1] === "open-calls" ? route[2].replace(/^school:/, "listing:") : route[2];
                return document.getElementById("record-" + id)?.closest(".panel")?.id !== route[1];
              }
              return !document.getElementById(hash);
            } catch {
              return true;
            }
          });
        return {
          title: document.title,
          hasMain: Boolean(document.querySelector("main")),
          hasViewport: Boolean(document.querySelector('meta[name="viewport"]')),
          rootWidth,
          width,
          frameEdges,
          missingAnchors: [...new Set(missingAnchors)],
        };
      });

      if (!result.hasMain) failures.push(`${path} [${viewport.width}]: missing main landmark`);
      if (!result.hasViewport) failures.push(`${path} [${viewport.width}]: missing viewport meta`);
      if (result.rootWidth > result.width + 2) {
        failures.push(`${path} [${viewport.width}]: horizontal overflow (${result.rootWidth}px > ${result.width}px)`);
      }
      for (const edge of result.frameEdges) {
        failures.push(`${path} [${viewport.width}]: ${edge.element} outside viewport (${edge.left}–${edge.right}px)`);
      }
      for (const href of result.missingAnchors) {
        failures.push(`${path} [${viewport.width}]: broken in-page link ${href}`);
      }
      if (!result.title.trim()) failures.push(`${path} [${viewport.width}]: empty document title`);
      if (path === "index.html") {
        await page.waitForFunction(() => !!document.querySelector("#nextList .agenda-row, #clearBoard"));
        if (/待复核|核对 \d{4}/.test(await page.locator("#nextList").innerText())) {
          failures.push("Review queue labels leaked into the public agenda");
        }
        const stamp=page.locator("#boardUpdated");
        await stamp.waitFor({state:"visible"});
        const positioned=await stamp.evaluate(t=>{
          const rect=t.getBoundingClientRect();
          return rect.bottom<=document.querySelector("#home-title").getBoundingClientRect().top &&
            rect.left>=0 && rect.right<=innerWidth && t.getClientRects().length===1;
        });
        if(!positioned) failures.push("Homepage update time wraps or overlaps at "+viewport.width);
        const scenes=page.locator('.stage-pick:visible');
        await scenes.nth(2).waitFor();
        const search=page.locator('#boardSearch');
        const original=await search.boundingBox();
        await scenes.nth(1).click();
        await page.keyboard.press('ArrowRight');
        if (await scenes.nth(2).getAttribute('aria-pressed')!=='true' ||
            await page.locator('.opening .stage.is-current').count()!==1 ||
            !await page.locator('.stage-toggle.paused').isVisible() ||
            JSON.stringify(original)!==JSON.stringify(await search.boundingBox())) {
          failures.push('Cover switch, keyboard navigation or fixed search failed at '+viewport.width);
        }
        await scenes.first().click();
        await page.waitForSelector('#boardSearch[data-ready][data-directory]');
        for(const [text,match] of [['艺术指导 硕士','/school:3'],['钢琴 硕士','/school:3'],
          ['罗马 钢琴','/school:3'],['维也纳 Opernkorrepetition','performing-arts-vienna'],
          ['慕尼黑 合作钢琴','theater-munchen']]){
          await page.fill('#query',text);
          const hits=page.locator('#directoryHits a');
          const paths=await hits.evaluateAll(links=>links.map(a=>a.getAttribute('href')));
          if(!paths.some(path=>path.endsWith(match))||new Set(paths).size!==paths.length||
            !await page.locator('#directoryHits').isVisible()||await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)){
            failures.push('Programme search failed '+text+' '+viewport.width);
          }
        }
        await page.fill('#query','罗马 钢琴');
        await page.locator('#query').press('Enter');
        if(await page.locator('#dates [data-day]').count())failures.push('Directory-only match on calendar');
        await page.screenshot({path:'artifacts/programme-'+viewport.width+'.png',animations:'disabled'});
        await page.locator('#showMore').click();
        // Exercise the current catalog without hard-coding a particular season.
        const target = await page.evaluate(() => {
          const {catalog,day,upcoming}=window.Opera;
          const available=[...catalog.values()].filter(r=>r.type==="master" && r.state==="open" && r.session && upcoming(r.deadline));
          const course=available.find(r=>r.repertoire) || available[0];
          if (!course) return null;
          const date=day(course.deadline);
          const month=d=>Number(d.slice(0,4))*12+Number(d.slice(5,7));
          return {date,months:month(date)-month(day()),session:course.session,path:course.path};
        });
        if (target && target.months<=12) {
          for (let n=0;n<target.months;n++) await page.locator("#nextMonth").click();
          const day=page.locator('[data-day="'+target.date+'"]');
          await day.click();
          const root=viewport.width<850?"#dayDetails":"#nextList";
          const link=page.locator(root+' a[href="'+target.path+'"]');
          if (!(await link.isVisible()) || !(await link.innerText()).includes(target.session)) {
            failures.push("Selected deadline does not identify its course session");
          }
          if (viewport.width>=850 && await page.locator("#dayDetails").isVisible()) {
            failures.push("The calendar repeats the desktop agenda");
          }
          if (await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)) {
            failures.push("Selected calendar day overflows at "+viewport.width);
          }
          if ([1440,390,320].includes(viewport.width)) {
            await link.scrollIntoViewIfNeeded();
            await page.screenshot({path:"artifacts/calendar-"+viewport.width+".png",animations:"disabled"});
          }
          await day.click();
          if (await page.locator("#dayDetails").isVisible()) failures.push("Calendar selection did not clear");
        }
        if ([1440,390,320].includes(viewport.width)) {
          await page.addScriptTag({content:axe.source});
          const checkAccessibility = async state => {
            const violations = await page.evaluate(async () => {
              const result = await window.axe.run(document, {
                runOnly: {type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}
              });
              return result.violations.map(v=>[v.id,v.impact,v.nodes.map(n=>n.target)]);
            });
            for (const [rule,impact,nodes] of violations) {
              failures.push(state+" ["+viewport.width+"] "+impact+" "+rule+" "+JSON.stringify(nodes.slice(0,4)));
            }
          };
          await checkAccessibility("agenda");
          await page.waitForSelector("#europeInstitutions .europe-institution-card",{state:"attached"});
          await page.fill("#query","德国慕尼黑");
          const first=page.locator("#directoryHits a").first();
          await first.waitFor();
          if (!/München/i.test(await first.innerText())) failures.push("Missing bilingual Munich result");
          if (await page.locator("#dates [data-day]").count()) failures.push("School leaked into calendar");
          await page.locator("#query").press("Enter");
          await checkAccessibility("directory search");
          if (await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)) {
            failures.push("Directory results overflow at "+viewport.width);
          }
          await page.screenshot({path:"artifacts/search-"+viewport.width+".png",animations:"disabled"});
          const id=(await first.getAttribute("href")).split("/")[1];
          await first.click();
          await page.waitForFunction(id=>document.activeElement?.id==="record-"+id,id);
          await page.fill("#europeSearchInput","Munchen");
          if (!await page.locator(".europe-institution-card:visible").count()) failures.push("Missing unaccented match");
          await page.locator('#conservatori [data-back="tiles"]').first().click();
          await page.locator('.tile[data-open="music-library"]').click();
          const aria = page.locator('.music-feature-item[data-suggest="La donna è mobile"]');
          await aria.waitFor();
          await checkAccessibility("score list");
          await aria.click();
          await page.locator(".music-score a[download]").first().waitFor();
          await checkAccessibility("score details");
        }
      }
    } catch (error) {
      failures.push(`${path} [${viewport.width}]: ${error.message}`);
    } finally {
      await page.close();
    }
  }
}

// Inject a mock promotion only in this browser. Never publish or follow its URL.
const promo = await browser.newPage({serviceWorkers:'block',reducedMotion:'reduce'});
promo.setDefaultTimeout(7500);
try {
  const ad={file:'piano.webp',name:'测试合作院校声乐大师班',ad:{url:'https://example.org/program',until:'2099-01-01T00:00:00Z'}};
  await promo.route('**/assets/home-stage.js*',async route=>{
    const response=await route.fetch();
    const body=(await response.text()).replace('const program = [','const program = ['+JSON.stringify(ad)+',');
    await route.fulfill({response,body});
  });
  await promo.goto(base+'/');
  await promo.locator('button[aria-label*="测试合作院校声乐大师班"]').click();
  const link=promo.locator('.stage-partner');
  if(!(await link.innerText()).includes('广告') || await link.getAttribute('href')!==ad.ad.url ||
     !(await link.getAttribute('rel')).includes('sponsored')) failures.push('Missing placement disclosure');
  for(const width of [320,390,621,700,768,1440]){
    await promo.setViewportSize({width,height:800});
    // Font loading and the live count can move the cover. Compare boxes in the same frame.
    const collisions=await promo.evaluate(async()=>{
      const check=()=>{
        const box=document.querySelector('#boardSearch').getBoundingClientRect();
        return ['.stage-partner','.stage-switch'].filter(selector=>{
          const rect=document.querySelector(selector).getBoundingClientRect();
          return !rect.width || !rect.height || !box.width || !box.height ||
            (rect.left<box.right && rect.right>box.left && rect.top<box.bottom && rect.bottom>box.top);
        });
      };
      const initial=check();
      await document.fonts.ready;
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return [...new Set([...initial,...check()])];
    });
    for(const selector of collisions) failures.push(selector+' overlaps search or is missing at '+width);
  }
  await promo.locator('.stage-pick').first().click();
  if(await link.isVisible() || await link.getAttribute('href')) failures.push('Inactive placement still linked');
} catch (error) {
  failures.push('Cover placement: '+error.message);
} finally {
  await promo.close();
}

// Keep browser-history gestures separate from safe-area changes and page scrolling.
const gesture = await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,serviceWorkers:'block'});
gesture.setDefaultTimeout(7500);
try {
  const session=await gesture.context().newCDPSession(gesture);
  await gesture.goto(base+'/');
  const picks=gesture.locator('.stage-pick:visible');
  await picks.nth(2).waitFor();
  await picks.first().tap();
  const titleBox=await gesture.locator('#home-title').boundingBox();
  for (const [from,to,index] of [[320,80,1],[80,320,0]]) {
    const send=(type,x)=>session.send('Input.dispatchTouchEvent',{
      type,touchPoints:x===null ? [] : [{x,y:titleBox.y+titleBox.height/2}]
    });
    await send('touchStart',from);
    for(let i=1;i<=6;i++)await send('touchMove',from+(to-from)*i/6);
    await send('touchEnd',null);
    await gesture.waitForFunction(i=>document.querySelectorAll('.stage-pick:not([hidden])')[i]?.getAttribute('aria-pressed')==='true',index);
  }
  await gesture.locator('.menu-switch').tap();
  await gesture.locator('#primaryNav').waitFor({state:'visible'});
} catch (error) {
  failures.push('Swipe or navigation after swipe: '+error.message);
} finally {
  await gesture.close();
}

// Simulate the OS-reserved pixels that a normal desktop viewport cannot reproduce.
const phone = await browser.newPage({
  viewport:{width:390,height:844}, isMobile:true, hasTouch:true, serviceWorkers:"block"
});
phone.setDefaultTimeout(7000);
try {
  const session = await phone.context().newCDPSession(phone);
  await phone.goto(base+"/index.html");
  await phone.evaluate(()=>document.fonts.ready);
  const mast = phone.locator(".mast");
  const normal = await mast.boundingBox();
  for (const [width,height,top,side,bottom] of [[390,844,59,0,34],[740,320,0,47,21],[390,844,0,0,0]]) {
    await phone.setViewportSize({width,height});
    await session.send("Emulation.setSafeAreaInsetsOverride",{insets:{top,left:side,right:side,bottom}});
    await phone.evaluate(()=>window.scrollTo(0,320));
    const row = await mast.boundingBox();
    if (row.y !== normal.y+top || row.height !== normal.height) failures.push("Incorrect sticky header inset at "+width+" / "+top);
    for (const selector of [".wordmark",".plan-nav",".menu-switch"]) {
      const box = await mast.locator(selector).boundingBox();
      if (box.y<top || box.x<side || box.x+box.width>width-side || box.height<44) {
        failures.push(selector+" touches an unsafe area or is too small at "+width+" / "+top);
      }
    }
    await phone.locator(".menu-switch").tap();
    const menu = phone.locator("#primaryNav");
    await menu.waitFor({state:"visible"});
    const panel = await menu.boundingBox();
    if (panel.y<row.y+row.height || panel.y+panel.height>height-bottom) failures.push("Menu outside safe area at "+width);
    await phone.locator(".menu-switch").tap();
    await phone.locator(".plan-nav").tap();
    await phone.locator("#planner").waitFor({state:"visible"});
    await phone.locator(".wordmark").tap();
    await phone.locator("#front").waitFor({state:"visible"});
  }
  // Check that an actual downloaded file can restore progress in empty storage.
  await phone.locator("[data-bookmark]:visible").first().tap();
  await phone.locator(".plan-nav").tap();
  const entry = phone.locator("#planner [data-entry]").first();
  await entry.locator("[data-stage]").selectOption("准备中");
  await entry.locator("[data-task]").first().check();
  const downloading = phone.waitForEvent("download");
  await phone.locator("#backupPlan").tap();
  const file = await (await downloading).path();
  await phone.evaluate(()=>localStorage.removeItem("operalab.applications.v1"));
  await phone.reload();
  await phone.locator("#planner").waitFor();
  if (await entry.count()) failures.push("Expected an empty list before import");
  await phone.locator("#planFile").setInputFiles(file);
  await entry.waitFor();
  if (await entry.locator("[data-stage]").inputValue()!=="准备中"
      || !await entry.locator("[data-task]").first().isChecked()) failures.push("Application progress lost");
  await entry.locator("[data-stage]").selectOption("已提交");
  await phone.locator("#planFile").setInputFiles(file);
  await phone.locator("#planFeedback").filter({hasText:"保留了本机进度"}).waitFor();
  if (await entry.locator("[data-stage]").inputValue()!=="已提交") failures.push("Backup overwrote newer progress");
} catch (error) {
  failures.push("Home screen navigation: "+error.message);
} finally {
  await phone.close();
}

// Reader checks use the same local server as the catalogue. Test the public and review views separately.
for (const viewport of viewports) {
  const page = await browser.newPage({viewport,serviceWorkers:"block"});
  page.setDefaultTimeout(7500);
  page.on("pageerror",error=>pageErrors.push("score reader: "+error.message));
  try {
    const launch = async (query,id) => {
      await page.fill("#musicSearchInput",query);
      await page.locator('.music-result .study-launch[data-study="mutopia-'+id+'"]').click();
    };
    const dialog = page.locator(".study-reader");
    // The production build must never contain the private review file.
    await page.route("**/.github/study/annotations.json", route=>route.fulfill({
      path:".github/study/annotations.json", contentType:"application/json"
    }));
    await page.goto(base+"/index.html?study=review");
    await page.locator('.tile[data-open="music-library"]').click();
    await launch("An die Musik",1001);
    await dialog.locator(".study-sheet img").waitFor();
    await page.addScriptTag({content:axe.source});
    const issues = await dialog.evaluate(async el=>(await window.axe.run(el,{
      runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}
    })).violations.map(v=>v.id));
    if (issues.length) failures.push("Reader accessibility "+viewport.width+" "+issues.join(", "));
    await page.screenshot({path:"artifacts/reader-"+viewport.width+".png",animations:"disabled"});
    await dialog.locator('[name="terms"]').uncheck();
    await dialog.locator(".study-locations button").first().click();
    if (await dialog.locator(".study-controls").innerText().then(s=>!s.includes("150%")))
      failures.push("Score zoom failed "+viewport.width);
    if (await dialog.evaluate(d=>d.scrollWidth>d.clientWidth+1 ||
        d.querySelector(".study-frame").getBoundingClientRect().bottom >
        d.querySelector(".study-notes").getBoundingClientRect().top+1 &&
        d.querySelector(".study-frame").getBoundingClientRect().right >
        d.querySelector(".study-notes").getBoundingClientRect().left+1))
      failures.push("Score and notes overlap or overflow "+viewport.width);
    await dialog.locator('[aria-label="下一页"]').click();
    await dialog.locator('img[alt*="第 2 页"]').waitFor();
    await dialog.getByText(/danke dir/).first().waitFor();
    await dialog.locator('[name="original"]').uncheck();
    if (await dialog.locator("img").isVisible()) failures.push("Original layer still visible");
    await page.keyboard.press("Escape");
    await dialog.waitFor({state:"detached"});
    await launch("Wiegenlied",1037);
    await dialog.getByText(/Christkindleins/).first().waitFor();
    await dialog.locator('[aria-label="关闭读谱"]').click();
    await launch("Vocalise 1",2247);
    await dialog.locator(".study-sheet img").waitFor();
    if (await dialog.locator('[name="lyrics"]').isEnabled()) failures.push("Unexpected vocalise lyrics");
    await page.keyboard.press("Escape");
    await page.fill("#musicSearchInput","");
    await page.check("#musicStudyOnly");
    const ready = page.locator(".music-row .study-launch");
    await ready.first().waitFor();
    const ids = await ready.evaluateAll(nodes => nodes.map(n=>n.dataset.study));
    if (new Set(ids).size!==ids.length || ids.length!==await page.locator(".music-row").count())
      failures.push("Reader list filter or duplicate edition "+viewport.width);
    for (const id of [368,435,580]) {
      await page.locator('.music-row [data-study="mutopia-'+id+'"]').click();
      await dialog.locator("img").waitFor();
      if (id===435) {
        await dialog.getByLabel("选择歌词段落").selectOption({label:"副歌"});
        await dialog.locator('img[alt*="第 2 页"]').waitFor();
        await dialog.locator(".study-notes h3").filter({hasText:"There's no place like home"}).waitFor();
        if (await dialog.locator(".study-notes small").first().innerText().then(s=>!s.startsWith("副歌")))
          failures.push("Chorus is mislabeled "+viewport.width);
        await dialog.getByLabel("选择歌词段落").selectOption("2");
        await dialog.locator('img[alt*="第 1 页"]').waitFor();
        await dialog.getByText(/I gaze on the moon/).waitFor();
        if (await dialog.getByText(/An exile from home/).count()) failures.push("Verse mixup");
      } else {
        await dialog.locator('[name="detail"]').check();
        await dialog.getByText(/待核对 ·/).first().waitFor();
      }
      if (await dialog.evaluate(d=>d.scrollWidth>d.clientWidth+1)) failures.push("Reader overflow "+id);
      await page.keyboard.press("Escape");
      await dialog.waitFor({state:"detached"});
    }
    await page.locator('[data-music-category="opera"]').click();
    if (await page.isChecked("#musicStudyOnly") || await page.isVisible("#musicStudyOnly"))
      failures.push("Opera category retained study filter");
    if (viewport.width===390) {
      await page.unroute("**/.github/study/annotations.json");
      await page.goto(base+"/index.html");
      await page.locator('.tile[data-open="music-library"]').click();
      let requests=0;
      const excerpt="**/data/study/libiamo-1.png";
      await page.route(excerpt,route=>++requests===1 ? route.fulfill({status:503,body:"Unavailable"}) : route.continue());
      await page.fill("#musicSearchInput","Libiamo");
      await page.locator(".music-result summary").filter({hasText:"分角色背词"}).click();
      await page.getByLabel("选择练习角色").selectOption("Violetta");
      await page.getByRole("button",{name:"看原文",exact:true}).click();
      await page.locator(".music-result strong").filter({hasText:"Tra voi, saprò dividere"}).waitFor();
      await page.locator('.music-result .study-launch[data-study="ia-31761034914499-brindisi"]').click();
      await dialog.locator("img").waitFor();
      if (requests!==2 || await dialog.locator(".study-layers").isVisible())
        failures.push("Facsimile recovery or original-only rendering failed");
      await page.keyboard.press("Escape");
      await dialog.waitFor({state:"detached"});
      await page.unroute(excerpt);
      await page.route("**/data/study/an-die-musik-1.png",route=>route.fulfill({body:"damaged",contentType:"image/png"}));
      await launch("An die Musik",1001);
      await dialog.getByText("重试",{exact:true}).waitFor();
      if (await dialog.locator("img").isVisible() || !await dialog.locator(".study-credit a").isVisible())
        failures.push("Corrupt page fallback failed");
      await page.unroute("**/data/study/an-die-musik-1.png");
      await dialog.getByText("重试",{exact:true}).click();
      await dialog.locator("img").waitFor();
      if (await page.evaluate(()=>performance.getEntriesByType("resource").some(r=>r.name.includes("/.github/"))))
        failures.push("Public reader requested review data");
      await page.keyboard.press("Escape");
      await dialog.waitFor({state:"detached"});
      await page.route("**/data/study/index.json",async route=>{
        const json = await (await route.fetch()).json();
        json.editions.find(e=>e.id==="mutopia-1001").sha256 = "wrong edition";
        await route.fulfill({json});
      });
      await launch("An die Musik",1001);
      await dialog.getByText(/无法核对这个版本/).waitFor();
      if (await dialog.locator("img").count()) failures.push("Swapped edition displayed");
    }
  } catch (error) {
    failures.push("Score reader ["+viewport.width+"]: "+error.message);
  } finally { await page.close(); }
}

// Start at a static record, not a loaded app. The link pins both the edition and the page.
for (const width of [320,390,1440]) {
  const page=await browser.newPage({viewport:{width,height:800},serviceWorkers:"block"});
  page.setDefaultTimeout(7500);
  page.on("pageerror",error=>pageErrors.push("score link: "+error.message));
  try {
    let calls=0;
    await page.route("**/data/repertoire.json",route=>++calls===1
      ? route.fulfill({status:503,body:"Unavailable"}) : route.continue());
    await page.addInitScript(()=>Object.defineProperty(navigator,"clipboard",{value:undefined}));
    await page.goto(base+"/music/mutopia-435/");
    await page.getByRole("link",{name:"在线读谱",exact:true}).click();
    const reader=page.locator(".study-reader[open]");
    await reader.locator('img[alt*="第 1 页"]').waitFor();
    if (calls!==2) throw Error("Expected one catalogue retry");
    await reader.getByLabel("下一页").click();
    await reader.locator('img[alt*="第 2 页"]').waitFor();
    await reader.getByLabel("复制本页链接").click();
    const url=await reader.getByLabel("手动复制本页链接").inputValue();
    if (url!==page.url() || !/#music-library\/mutopia-435\/2\/[a-f0-9]{64}$/.test(url)) throw Error("Wrong page URL");
    if (await reader.evaluate(d=>d.scrollWidth>d.clientWidth+1)) throw Error("Link field overflow");
    await page.keyboard.press("Escape");
    await reader.waitFor({state:"detached"});
    await page.waitForURL(base+"/#music-library");
    let requests=0;
    await page.route("**/data/study/index.json",route=>++requests===1
      ? route.fulfill({status:503,headers:{"Retry-After":"60"},body:"Busy"}) : route.continue());
    await page.goto(url);
    await reader.getByLabel("重试载入版本资料").click();
    await reader.locator('img[alt*="第 2 页"]').waitFor();
    if (requests!==2) throw Error("Unexpected index retries");
    await page.goBack();
    await reader.waitFor({state:"detached"});
    await page.goForward();
    await reader.locator('img[alt*="第 2 页"]').waitFor();
    for (const bad of [url.replace("/2/","/3/"),url.slice(0,-64)+"0".repeat(64),url+"/extra"]) {
      await page.goto(bad);
      await page.locator("#studyLinkStatus").waitFor();
      if (await reader.count()) throw Error("Stale link displayed");
    }
    if (requests!==3) throw Error("Invalid link requested an index");
    console.log(width,"static detail, bounded retry, exact page, copy fallback, history and stale link checks passed");
  } catch (error) {
    failures.push("Score link ["+width+"]: "+error.message);
  } finally { await page.close(); }
}

async function captureOpportunitySamples() {
  fs.mkdirSync("artifacts", { recursive: true });
  for (const viewport of [{ width: 1440, height: 1100 }, { width: 390, height: 844 }]) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
    page.setDefaultTimeout(12000);
    page.on("pageerror", (error) => pageErrors.push(`index.html opportunity sample: ${error.message}`));
    try {
      await page.goto(`${base}/index.html`, { waitUntil: "domcontentloaded", timeout: 45000 });
      const suffix = viewport.width < 500 ? "mobile" : "desktop";
      await page.locator('.tile[data-open="open-calls"]').click();
      await page.waitForFunction(() => {
        const panel = document.querySelector("#open-calls");
        const list = document.querySelector("#opportunities");
        return panel && !panel.hidden && list && (list.querySelector(".opportunity-card, .empty") || list.textContent.trim());
      }, null, { timeout: 20000 });
      if (viewport.width < 500) {
        const cards = page.locator("#opportunities .opportunity-card:visible");
        const search = page.getByRole("searchbox", { name: "关键词" });
        const before = await cards.count();
        for(const subject of ['opera_coaching','collaborative_piano','piano','vocal','']){
          const control=page.locator('#open-calls [data-subject="'+subject+'"]');
          await control.click();
          const showVoices=!subject||subject==='vocal';
          if(await page.locator('#callVoice').isVisible()!==showVoices ||
             (!showVoices && (await search.getAttribute('placeholder')).includes('男高音')))failures.push('voice filter mismatch '+subject);
          const ids=await cards.evaluateAll(rows=>rows.map(r=>r.id));
          const expected=await page.evaluate(subject=>[...Opera.catalog.values()].filter(r=>r.id.startsWith('call:')&&Opera.fits(r,subject)).map(r=>'record-'+r.id),subject);
          if(new Set(ids).size!==ids.length||expected.some(id=>!ids.includes(id))||ids.some(id=>id.startsWith('record-call:')&&!expected.includes(id)))failures.push('discipline mismatch '+subject);
          if(!await control.evaluate(b=>b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth&&document.documentElement.scrollWidth<=innerWidth+1))failures.push('discipline control size '+subject);
        }
        await page.locator('#open-calls [data-subject="piano"]').click();
        await page.goto(base+'/masterclasses.html',{waitUntil:'domcontentloaded'});
        await page.waitForSelector('#masterCards .master-card, #masterCards .master-empty');
        if(await page.locator('#masterList [data-subject="piano"]').getAttribute('aria-pressed')!=='true' ||
           (await page.locator('.master-kind').allTextContents()).some(label=>!label.includes('钢琴'))) failures.push('course discipline persistence');
        await page.locator('#masterClear').click();
        await page.goto(base+'/index.html#open-calls',{waitUntil:'domcontentloaded'});
        await page.waitForSelector('#callQuery');
        const choirBefore = (await cards.locator(".badge").allTextContents()).filter(label => label === "合唱团招募").length;
        if (before && choirBefore) {
          await search.fill("coro");
          await page.waitForFunction(count =>
            document.querySelectorAll("#opportunities .opportunity-card:not([hidden])").length === count,
            choirBefore);
          const labels = await cards.locator(".badge").allTextContents();
          if (!labels.every(label => label === "合唱团招募")) failures.push("mobile opportunities: Italian choir search shows a non-choir card");
          await page.getByRole("button", { name: "清除筛选" }).click();
          if (await cards.count() !== before) failures.push("mobile opportunities: reset did not restore the full list");
          if (!(await search.evaluate(input => input === document.activeElement))) failures.push("mobile opportunities: reset did not restore search focus");
        }
      }
      let text = await page.locator("#open-calls").innerText();
      if (text.includes("核验时间：")) failures.push("opportunity discovery: exact verification times should not be shown");
      await page.evaluate(() => {
        document.documentElement.style.scrollBehavior = "auto";
        const panel = document.querySelector("#open-calls");
        window.scrollTo(0, panel.offsetTop - 96);
      });
      await page.waitForFunction(() => document.querySelector("#open-calls").getBoundingClientRect().top >= 0 && document.querySelector("#open-calls").getBoundingClientRect().top < 120, null, { timeout: 5000 });
      await page.screenshot({ path: `artifacts/audition-${suffix}.png`, animations: "disabled" });

      await page.goto(`${base}/index.html`, { waitUntil: "domcontentloaded", timeout: 45000 });
      await page.locator('.tile[data-open="conservatori"]').click();
      await page.waitForFunction(() => document.querySelectorAll("#consGroups .cons-card").length > 0, null, { timeout: 20000 });
      text = await page.locator("#conservatori").innerText();
      if (!text.includes("本站数据最近更新") || !text.includes("非院校公告发布日期")) failures.push("admissions: missing honest data-refresh timestamp and source-date distinction");
      const school = page.locator("#consGroups .cons-card").first();
      await school.locator("summary").first().click();
      if (!(await school.innerText()).includes("招生与报名入口（院校官网）")) failures.push("admissions: first-party admissions entry link missing from expanded school record");
      await page.evaluate(() => {
        document.documentElement.style.scrollBehavior = "auto";
        const panel = document.querySelector("#conservatori");
        window.scrollTo(0, panel.offsetTop - 96);
      });
      await page.waitForFunction(() => document.querySelector("#conservatori").getBoundingClientRect().top >= 0 && document.querySelector("#conservatori").getBoundingClientRect().top < 120, null, { timeout: 5000 });
      await page.screenshot({ path: `artifacts/admissions-${suffix}.png`, animations: "disabled" });
    } catch (error) {
      failures.push(`admissions/audition screenshot [${viewport.width}]: ${error.message}`);
    } finally {
      await page.close();
    }
  }
}

await captureOpportunitySamples();

async function auditionAllOpenOpportunitiesCheck() {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(12000);
  page.on("pageerror", (error) => pageErrors.push(`index.html open opportunities: ${error.message}`));
  try {
    await page.goto(`${base}/index.html`, { waitUntil: "domcontentloaded", timeout: 45000 });
    await page.locator('.tile[data-open="open-calls"]').click();
    await page.waitForFunction(() => {
      const panel = document.querySelector("#open-calls");
      const list = document.querySelector("#opportunities");
      return panel && !panel.hidden && list && (list.querySelector(".opportunity-card, .empty") || list.textContent.trim());
    });
    const result = await page.locator("#open-calls").evaluate((panel) => ({
      searchControls: panel.querySelector("#opportunitySearch, #opportunityTypeFilter, #opportunityVoiceFilter, #opportunityIntent") !== null,
      cards: panel.querySelectorAll("#opportunities .opportunity-card").length
    }));
    if (result.searchControls) failures.push("open opportunities should not expose unfinished search controls");
  } catch (error) {
    failures.push(`audition all-open-opportunities view failed: ${error.message}`);
  } finally {
    await page.close();
  }
}

await auditionAllOpenOpportunitiesCheck();

async function interactionCheck(path, selector, label, verify) {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(7000);
  page.on("pageerror", (error) => pageErrors.push(`${path} interaction: ${error.message}`));
  try {
    await page.goto(`${base}/${path}`, { waitUntil: "domcontentloaded", timeout: 45000 });
    await page.waitForTimeout(900);
    const control = page.locator(selector).first();
    if (await control.count()) {
      await control.click();
      const passed = await verify(page);
      if (!passed) failures.push(`${path}: interaction did not respond — ${label}`);
    } else {
      failures.push(`${path}: expected interactive control not found — ${label}`);
    }
  } catch (error) {
    failures.push(`${path}: interaction check failed — ${label}: ${error.message}`);
  } finally {
    await page.close();
  }
}

await interactionCheck(
  "index.html",
  '.tile[data-open="music-library"]',
  "locate an aria in a volume and follow a cross-page lyric",
  async (page) => {
    await page.locator('[data-suggest="Carmen"]').waitFor();
    await page.locator(".score-invite a").first().click();
    const sample=page.locator("dialog.study-reader");
    await sample.locator(".study-sheet img").waitFor();
    if (await sample.locator(".study-notes section").count()!==6) throw Error("Handout content");
    await sample.locator('[name="terms"]').uncheck();
    if (await sample.locator(".study-notes section").count()!==2) throw Error("Independent lyric layer");
    await sample.locator(".study-locations button").last().click();
    // Both arrows are pseudo-elements. Verify their tips against the scaled scan, including scrolling.
    const checkPointer = async (x,y) => {
      const good = await sample.locator(".study-frame i").evaluate((m,[x,y])=>{
        const f=m.parentElement.getBoundingClientRect();
        const img=m.parentElement.querySelector("img").getBoundingClientRect();
        const left=getComputedStyle(m,"::before"), top=getComputedStyle(m,"::after");
        const row=parseFloat(left.top)+parseFloat(left.borderTopWidth);
        const col=parseFloat(top.left)+parseFloat(top.borderLeftWidth);
        return !m.hidden && getComputedStyle(m).visibility==="visible" &&
          left.content!=="none" && top.content!=="none" && row>10 && row<f.height-10 && col>10 && col<f.width-10 &&
          Math.abs(f.left+col-img.left-img.width*x/1000)<2 && Math.abs(f.top+row-img.top-img.height*y/1000)<2;
      },[x,y]);
      if (!good) throw Error("Pointer missed lyric");
    };
    await checkPointer(642,696);
    await sample.locator('[aria-label="下一页"]').click();
    await sample.locator(".study-notes h3").filter({hasText:"spuntò"}).waitFor();
    await sample.locator(".study-locations button").last().click();
    await checkPointer(217,178);
    await sample.locator('[name="lyrics"]').uncheck();
    if (await sample.locator(".study-notes").isVisible()) throw Error("Lyrics still visible");
    await page.keyboard.press("Escape");
    await sample.waitFor({state:"detached"});
    await page.locator('[data-suggest="Carmen"]').waitFor();
    for (const [q, pageNo] of [["星光灿烂",302], ["冰凉的小手",66], ["这位小姐，那位太太",16]]) {
      await page.fill("#musicSearchInput",q);
      await page.locator("#musicSearchForm button").click();
      const card=page.locator(".music-result").first();
      await card.locator('.sheet-actions a[href$="#page='+pageNo+'"]').waitFor();
      if(await card.locator("[download]").count()) return false;
    }
    await page.fill("#musicSearchInput","偷洒一滴泪");
    await page.locator("#musicSearchForm button").click();
    await page.locator('.music-result a[href="study/lagrima/"]').first().click();
    await page.waitForFunction(()=>document.images.length===5&&[...document.images].every(i=>i.naturalWidth));
    await page.locator("#magnify").click();
    if (!await page.locator(".strip").first().evaluate(s=>s.scrollWidth>s.clientWidth)) return false;
    for (const cue of ["tempo","soft","grow","ease","tear","eyes"]) {
      const control=page.locator('[data-cue="'+cue+'"]');
      await control.click();
      if(await control.getAttribute("aria-pressed")!=="true" ||
         await page.locator("[data-mark].selected").count()!==(cue==="eyes"?2:1)) return false;
    }
    if (!await page.locator(".strip").last().evaluate(s=>s.scrollLeft>0)) return false;
    await page.keyboard.press("Enter");
    await page.locator("#magnify").click();
    if (await page.locator("[data-mark].selected").count()) return false;
    await page.addScriptTag({content:axe.source});
    if ((await page.evaluate(async ()=>(await window.axe.run(document)).violations.length))) return false;
    const [download]=await Promise.all([page.waitForEvent("download"),page.locator("a[download]").click()]);
    return !await download.failure() && download.suggestedFilename()==="opera-lab-lagrima.pdf";
  }
);

await interactionCheck(
  "index.html",
  '.tile[data-open="music-library"]',
  "filter vocal scores and download an aria on mobile",
  async (page) => {
    const rows = page.locator("#musicSearchResults .music-row");
    await rows.first().waitFor();
    if (await page.evaluate(() => performance.getEntriesByType("resource").some(r => r.name.includes("/data/scores/")))) return false;
    const available = rows.locator('a[href^="data/scores/"]');
    const count = await available.count();
    if (!count || !(await rows.locator('a[href^="https://imslp.org/"]').count())) return false;
    await page.check("#musicPdfOnly");
    if (await rows.count() !== count || await available.count() !== count) return false;
    const title = page.locator('.music-feature-item[data-suggest="La donna è mobile"]');
    await title.click();
    const card = page.locator(".music-result").first();
    const link = "data/scores/la-donna-e-mobile.pdf";
    if (await card.locator(".sheet-actions .sheet-link").getAttribute("href") !== link) return false;
    await card.locator('.music-score a[href*="/rigolettooperain"]').first().waitFor();
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) return false;
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      card.locator("a[download]").click()
    ]);
    if (await download.failure() || download.suggestedFilename() !== link.split("/").pop()) return false;
    await page.selectOption("#musicVoiceFilter","soprano");
    await page.locator('[data-music-category="piano"]').click();
    await rows.locator('a[href^="https://archive.org/details/"]').first().waitFor();
    if (await page.locator("#musicVoiceFilter").isVisible() || await page.locator("#musicPdfOnly").isChecked()
      || await page.locator("#musicStudyOnly").isVisible() || await page.locator(".score-invite").isVisible()) return false;
    await page.locator('[data-music-category="all"]').click();
    if (!await page.locator("#musicVoiceFilter").isVisible() || await page.locator("#musicVoiceFilter").inputValue()!=="all"
      || !await page.locator(".score-invite").isVisible()) return false;
    await page.locator('[data-music-category="opera"]').click();
    if (await page.locator("#musicVoiceFilter").isVisible()) return false;
    if (await rows.locator('a[href^="data/scores/"]').count()) return false;
    await page.locator('[data-suggest="Carmen"]').click();
    if (!/全剧钢琴声乐谱/.test(await card.innerText()) || await card.locator(".music-text").count()) return false;
    await page.locator('[data-music-category="all"]').click();
    await page.fill("#musicSearchInput", "La luna y la muerte");
    await page.locator("#musicSearchForm button").click();
    if (await card.locator('a[href^="https://archive.org/search?"]').count() !== 1) return false;
    await page.fill("#musicSearchInput", "Nessun dorma");
    await page.locator("#musicSearchForm button").click();
    return await card.locator('a.sheet-link[href^="https://imslp.org/"]').count() === 1 &&
      await card.locator("a[download]").count() === 0;
  }
);
await interactionCheck(
  "index.html",
  '.tile[data-open="open-calls"]',
  "open the auditions and competitions panel",
  (page) => page.locator("#open-calls").evaluate((element) => !element.hidden)
);
await interactionCheck(
  "masterclasses.html",
  'a[href="#masterList"]',
  "navigate to the verified course list",
  (page) => page.evaluate(() => location.hash === "#masterList")
);
await interactionCheck(
  "masterclasses.html",
  "#masterSearch",
  "search official masterclasses by teacher and inspect official evidence",
  async (page) => {
    await page.waitForFunction(() => document.querySelectorAll("#masterCards .master-card").length > 0);
    const title = await page.locator("#masterCards .master-card h3").first().innerText();
    if (!title) return false;
    await page.locator("#masterSearch").fill(title);
    await page.waitForFunction(() => document.querySelector("#masterResultStatus")?.textContent?.startsWith("显示 1 /"));
    const found = await page.locator("#masterCards .master-card").count();
    await page.locator("#masterCards .master-evidence summary").first().click();
    const evidenceOpened = await page.locator("#masterCards .master-evidence[open]").count();
    await page.locator("#masterClear").click();
    const cleared = await page.locator("#masterSearch").inputValue();
    await page.locator("#courseState").selectOption("unconfirmed");
    const pending = page.locator("#masterCards .master-card");
    if(await pending.locator('.master-link-primary,[download]').count()||
       (await pending.allInnerTexts()).some(t=>!t.includes("报名待确认")||!t.includes("原公告截止")))return false;
    await page.locator("#masterClear").click();
    const cityOption = page.locator("#masterCity option").nth(1);
    const cityValue = await cityOption.getAttribute("value");
    if (!cityValue) return false;
    await page.locator("#masterCity").selectOption(cityValue);
    const cityMatches = await page.locator("#masterCards .master-card .master-fact").evaluateAll((facts) => {
      const selected = document.querySelector("#masterCity").value;
      const locations = facts.filter((fact) => fact.querySelector("dt")?.textContent === "地点");
      return locations.length > 0 && locations.every((fact) => fact.querySelector("dd")?.textContent.includes(selected));
    });
    await page.locator("#masterClear").click();
    await page.locator("#masterDeadline").selectOption("known");
    const deadlineMatches = await page.locator("#masterCards .master-card").evaluateAll((cards) => cards.length > 0 && cards.every((card) => [...card.querySelectorAll(".master-fact dt")].some((label) => label.textContent === "报名截止")));
    await page.locator("#masterClear").click();
    return found === 1 && evidenceOpened === 1 && cleared === "" && cityMatches && deadlineMatches;
  }
);
await interactionCheck(
  "masterclasses.html",
  "#masterCards .master-card h3 a",
  "open and return from a shareable official course detail page",
  async (page) => {
    await page.waitForFunction(() => document.querySelectorAll("#masterCards .master-card").length > 0);
    await page.locator("#masterCards .master-card h3 a").first().click();
    await page.waitForURL((url) => url.searchParams.has("id"));
    const detailView = await page.locator("#master-list-title").innerText() === "课程详情" &&
      await page.locator("#masterCards .master-card").count() === 1 &&
      await page.locator("#masterFilters").isHidden();
    await page.locator("#masterDetailBack").click();
    await page.waitForURL((url) => !url.searchParams.has("id"));
    return detailView && await page.locator("#masterCards .master-card").count() > 0;
  }
);
async function checkPlate(page, number, selector = "#plateImage") {
  const image = page.locator(selector);
  await image.evaluate(img => img.decode());
  if (!(await image.isVisible()) || !(await image.getAttribute("src")).endsWith("Gray"+number+".png")) {
    throw Error("Missing or incorrect plate "+number);
  }
  const credit = page.locator(selector === "#upperView" ? "#upperSource" : "#plateCredit");
  if (!(await credit.getAttribute("href")).endsWith("File:Gray"+number+".png")) throw Error("Wrong figure credit");
}
await interactionCheck(
  "voice-anatomy.html",
  '[data-pin="nose"]',
  "select an anatomy structure",
  async (page) => {
    if (await page.locator('[data-organ-select="nose"]').getAttribute("aria-pressed") !== "true") return false;
    if (await page.locator("#organTitle").innerText() !== "鼻腔") return false;
    for (const [organ, figure] of Object.entries({nose:994,palate:994,tongue:994,pharynx:994,larynx:994,trachea:994,
                                                lungs:970,diaphragm:391,ribs:965,abdomen:392})) {
      await page.selectOption("#organChooser",organ);
      await checkPlate(page,figure);
      if (!await page.locator('[data-pin="'+organ+'"][aria-pressed="true"]').isVisible()) throw Error(organ+" landmark");
    }
    await page.selectOption("#organChooser", "diaphragm");
    if (!(await page.locator("#plateImage").getAttribute("src")).endsWith("Gray391.png")) return false;
    await page.locator("#enlarge").click();
    await page.locator("#more").click();
    if (await page.locator("#fit").innerText() !== "200%") return false;
    await page.addScriptTag({content:axe.source});
    const zoomIssues = await page.locator("#lightbox").evaluate(async el => (await window.axe.run(el,{
      runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}
    })).violations.map(v=>v.id));
    if (zoomIssues.length) throw Error("Image dialog accessibility: "+zoomIssues.join(", "));
    await page.keyboard.press("Escape");
    await page.locator('[data-breath="phonate"]').click();
    return (await page.locator("#air").innerText()).includes("声带");
  }
);
await interactionCheck(
  "larynx-mechanism.html",
  '[data-mode="lca"]',
  "switch the laryngeal mechanism",
  async (page) => {
    if (await page.locator('[data-mode="lca"]').getAttribute("aria-pressed") !== "true") return false;
    for (const [mode,fig,id] of [["lca",959,"lateral_cricoarytenoid"],["pca",958,"posterior_cricoarytenoid"],
        ["ia",958,"interarytenoid"],["ta",959,"thyroarytenoid"],["ct",957,"cricothyroid"]]) {
      await page.locator('[data-mode="'+mode+'"]').click();
      await checkPlate(page,fig);
      if (new URL(page.url()).searchParams.get("mode") !== mode ||
          await page.locator("#target").innerText() !== mode.toUpperCase() ||
          await page.locator("#muscleLink").getAttribute("href") !== "voice-lab.html?id="+id+"_muscle") {
        throw Error(mode+" caption, URL or dictionary link");
      }
    }
    await page.locator("#labels").click();
    if (await page.locator("#target").isVisible()) return false;
    await page.locator("#labels").click();
    if (!await page.locator("#target").isVisible()) return false;
    for (const n of [960,956]) {
      await page.locator('[data-view="'+n+'"]').click();
      await checkPlate(page,n,"#upperView");
    }
    await page.locator("#modelStudy summary").click();
    return await page.locator("#loadModel").isVisible() && !await page.locator("#larynxModelFrame[src]").count();
  }
);
await interactionCheck(
  "voice-lab.html",
  "#list .item",
  "select a vocal structure",
  async (page) => {
    if (!await page.locator("#detail").evaluate(element => element.textContent.trim().length > 0)) return false;
    await page.locator("#returnList").click();
    const total = await page.locator("#list .item").count();
    for (const [term,expected] of [["PCA","环杓后肌"],["ta","甲杓肌"],["musculus cricothyroideus","环甲肌"],
                                  ["soft palate","软腭"],["声门裂","声门"]]) {
      await page.fill("#q",term);
      if (await page.locator("#list .item").count() !== 1 ||
          !(await page.locator("#detail h2").innerText()).includes(expected)) throw Error("Lookup: "+term);
      if (!await page.locator('#detail .sources a[href^="https://"]').count()) throw Error("No source: "+term);
    }
    await page.fill("#q","no-such-structure");
    if (await page.locator("#detail").isVisible()) return false;
    await page.locator("#reset").click();
    return total >= 47 && await page.locator("#list .item").count() === total;
  }
);


await interactionCheck(
  "index.html",
  '.tile[data-open="conservatori"]',
  "open the conservatory panel and filter the European institution directory",
  async (page) => {
    await page.waitForFunction(
      () => document.querySelectorAll("#europeInstitutions .europe-country-group").length > 0,
      { timeout: 12000 }
    );
    const total = await page.locator("#europeInstitutions .europe-institution-card").count();
    const resp = await page.request.get(base+"/data/europe_institutions.json");
    const directory = await resp.json();
    const ids = new Set(directory.items.map(item => item.id));
    if (total !== directory.total_institutions || total !== directory.items.length || ids.size !== total ||
        !directory.countries.includes("United Kingdom") || !directory.countries.includes("Italy")) return false;
    const schools=page.locator("#consGroups .cons-card");
    for(const id of ["opera_coaching","collaborative_piano","piano"]){
      await page.locator('#conservatori [data-subject="'+id+'"]').click();
      await page.locator("#consLevelFilter").selectOption("biennio");
      if(await schools.count()<6||await schools.locator(".cons-state").filter({hasText:"报名中"}).count())return false;
      const links=await schools.locator(".program-links a").allTextContents();
      if(links.length<6||links.some(t=>!t.includes("硕士")))return false;
      if(await schools.locator(".cons-zh").count())return false;
    }
    await page.locator('#conservatori [data-subject=""]').click();
    await page.locator("#consLevelFilter").selectOption("all");
    await page.locator("#europeCountryFilter").selectOption("Germany");
    await page.waitForFunction(
      () => document.querySelectorAll("#europeInstitutions .europe-country-group").length === 1,
      { timeout: 7000 }
    );
    return (await page.locator("#europeInstitutions .europe-country-group summary").innerText()).includes("德国");
  }
);

await interactionCheck(
  "index.html", "#ol-contact", "accessible feedback dialog and unchanged QR download",
  async page => {
    const modal=page.locator("#ol-feedback");
    // Capture even keepalive POSTs inside the page before they reach Chromium's
    // network service. The real operations endpoint must never receive test data.
    await page.evaluate(()=>{
      const original=window.fetch;
      window.marketPosts=[];
      window.fetch=(url,init)=>{
        if(!String(url).includes('/api/market/'))return original(url,init);
        window.marketPosts.push(JSON.parse(init.body));
        return Promise.resolve(Response.json({ok:true}));
      };
    });
    await modal.locator("img").evaluate(img=>img.decode());
    await modal.locator("summary").first().click();
    await modal.locator("textarea").fill("请核对钢琴组日期");
    await modal.locator("[name=subject]").selectOption("piano");
    await modal.locator("[name=consent]").check();
    await modal.locator("[type=submit]").click();
    await modal.getByText("已收到，谢谢你的反馈。").waitFor();
    const sent=await page.evaluate(()=>window.marketPosts);
    if(sent.length!==1||sent[0].subject!=="piano"||!sent[0].consent)return false;
    await modal.locator("summary").first().click();
    await modal.locator("summary").last().click();
    await modal.locator("#ol-measure").check();
    if(!await page.evaluate(()=>window.marketPosts.some(x=>x.event==="new")))return false;
    await page.keyboard.press("Escape");
    await modal.waitFor({state:"hidden"});
    await page.waitForSelector('#boardSearch[data-ready][data-directory]');
    await page.locator('#nextList [data-bookmark]').first().click();
    for(const text of ['罗马 钢琴','无此项目4567','无此项目4567']){
      await page.fill('#query',text);
      await page.locator('#query').press('Enter');
    }
    const events=await page.evaluate(()=>window.marketPosts.filter(x=>x.event));
    if(['search-empty','search-hit','saved'].some(key=>events.filter(x=>x.event===key).length!==1)||
      events.some(x=>Object.keys(x).sort().join()!=='consent,event'))return false;
    await page.locator('[data-feedback="信息遗漏"]').click();
    if(await modal.locator('[name=kind]').inputValue()!=='信息遗漏'||await modal.locator('textarea').inputValue())return false;
    await modal.locator("summary").first().click();
    await modal.locator("#ol-measure").uncheck();
    if(await page.evaluate(()=>localStorage.getItem('operalab.voluntary.v1')))return false;
    await modal.locator("summary").last().click();
    const [download]=await Promise.all([page.waitForEvent("download"),modal.locator("a[download]").click()]);
    if(!fs.readFileSync(await download.path()).equals(fs.readFileSync("assets/wechat-contact.jpg"))) return false;
    await page.keyboard.press("Escape");
    await modal.waitFor({state:"hidden"});
    if(!await page.evaluate(()=>document.activeElement.dataset.feedback==="信息遗漏")) return false;
    await page.locator("#ol-contact").click();
    await page.mouse.click(2,2);
    await modal.waitFor({state:"hidden"});
    return await page.evaluate(()=>document.documentElement.style.overflow!=="hidden");
  }
);
await browser.close();

for (const error of pageErrors) failures.push(`JavaScript runtime error: ${error}`);

console.log(`Checked ${pages.length} pages at ${viewports.length} viewport widths and exercised 11 key interactions.`);
if (failures.length) {
  console.error(`Responsive smoke test failed with ${failures.length} issue(s):`);
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}
console.log("Responsive layout, in-page links, and key interactions passed.");
