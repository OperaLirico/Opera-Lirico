import { chromium } from "playwright";
import fs from "node:fs";

const base = (process.argv[2] || "http://127.0.0.1:4173").replace(/\/$/, "");
const pages = [
  "index.html",
  "masterclasses.html",
  "voice-anatomy.html",
  "larynx-mechanism.html",
  "voice-lab.html",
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
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
const failures = [];
const pageErrors = [];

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
              return !document.getElementById(decodeURIComponent(href.slice(1)));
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
    } catch (error) {
      failures.push(`${path} [${viewport.width}]: ${error.message}`);
    } finally {
      await page.close();
    }
  }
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
      if (!text.includes("数据读取时间不是公告更新时间")) failures.push("admissions: missing distinction between publisher content dates and background reads");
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

async function captureAnatomySamples() {
  fs.mkdirSync("artifacts", { recursive: true });
  for (const viewport of [{ width: 1440, height: 1100 }, { width: 390, height: 844 }]) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
    page.setDefaultTimeout(12000);
    page.on("pageerror", (error) => pageErrors.push(`voice-anatomy.html screenshot: ${error.message}`));
    try {
      await page.goto(`${base}/voice-anatomy.html`, { waitUntil: "domcontentloaded", timeout: 45000 });
      await page.locator("[data-organ-group='larynx']").click();
      await page.waitForFunction(() => document.querySelector("#organTitle")?.textContent === "喉头与声带");
      const suffix = viewport.width < 500 ? "mobile" : "desktop";
      await page.evaluate(() => {
        document.documentElement.style.scrollBehavior = "auto";
        const section = document.querySelector("#head-airway");
        window.scrollTo(0, section.offsetTop - 78);
      });
      await page.waitForFunction(() => {
        const top = document.querySelector("#head-airway").getBoundingClientRect().top;
        return top >= 0 && top < 100;
      }, null, { timeout: 5000 });
      await page.screenshot({ path: `artifacts/anatomy-${suffix}.png`, animations: "disabled", fullPage: true });
    } catch (error) {
      failures.push(`anatomy screenshot [${viewport.width}]: ${error.message}`);
    } finally {
      await page.close();
    }
  }
}

await captureAnatomySamples();

async function auditionNaturalLanguageSearchCheck() {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(12000);
  page.on("pageerror", (error) => pageErrors.push(`index.html audition search: ${error.message}`));
  try {
    await page.goto(`${base}/index.html`, { waitUntil: "domcontentloaded", timeout: 45000 });
    await page.locator('.tile[data-open="open-calls"]').click();
    await page.locator("#opportunitySearch").fill("30岁 男高音 免费 比赛");
    const intent = await page.locator("#opportunityIntent").innerText();
    for (const term of ["男高音", "声乐比赛", "30岁", "免费"]) {
      if (!intent.includes(term)) failures.push(`audition search did not recognize ${term}`);
    }
  } catch (error) {
    failures.push(`audition natural-language search failed: ${error.message}`);
  } finally {
    await page.close();
  }
}

await auditionNaturalLanguageSearchCheck();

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
  "voice-anatomy.html",
  "[data-organ-group='breath']",
  "switch anatomy system and select a breathing structure",
  async (page) => {
    await page.locator("[data-organ-group='breath']").click();
    const active = page.locator("[data-organ-select='trachea']");
    const title = await page.locator("#organTitle").textContent();
    const visible = await active.isVisible();
    const pressed = await active.getAttribute("aria-pressed");
    const reference = await page.locator("#anatomyModelFrame").getAttribute("src");
    return visible && pressed === "true" && title === "气管" && reference.includes("a7ac43a140644662a9b896b8a8a10f57");
  }
);
await interactionCheck(
  "larynx-mechanism.html",
  '[data-mode="lca"]',
  "switch the laryngeal mechanism",
  (page) => page.locator('[data-mode="lca"]').getAttribute("aria-pressed").then((value) => value === "true")
);
await interactionCheck(
  "voice-lab.html",
  "#list .item",
  "select a vocal structure",
  (page) => page.locator("#detail").evaluate((element) => element.textContent.trim().length > 0)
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
    if (total !== 105) return false;
    await page.locator("#europeCountryFilter").selectOption("Germany");
    await page.waitForFunction(
      () => document.querySelectorAll("#europeInstitutions .europe-country-group").length === 1,
      { timeout: 7000 }
    );
    return (await page.locator("#europeInstitutions .europe-country-group summary").innerText()).includes("德国");
  }
);

await browser.close();

for (const error of pageErrors) failures.push(`JavaScript runtime error: ${error}`);

console.log(`Checked ${pages.length} pages at ${viewports.length} viewport widths and exercised 6 key interactions.`);
if (failures.length) {
  console.error(`Responsive smoke test failed with ${failures.length} issue(s):`);
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}
console.log("Responsive layout, in-page links, and key interactions passed.");

