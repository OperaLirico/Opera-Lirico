#!/usr/bin/env node
/**
 * OperaLab static design audit.
 * Checks page landmarks and local HTML/CSS/JS references without dependencies.
 * This is a structural audit, not a visual or accessibility certification.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { isGoogleProof } from "./site-verification.mjs";

const root = process.cwd();
const htmlFiles = fs.readdirSync(root).filter((name) => name.endsWith(".html")).sort();
const pages = htmlFiles.filter((name) => !isGoogleProof(name));
const knownHtml = new Set(htmlFiles);
const results = [];
const issues = [];

function existsLocal(urlPath) {
  let decoded;
  try { decoded = decodeURIComponent(urlPath); } catch { decoded = urlPath; }
  let candidate = path.resolve(root, "." + decoded);
  if (!candidate.startsWith(root + path.sep) && candidate !== root) return false;
  if (decoded.endsWith("/")) candidate = path.join(candidate, "index.html");
  return fs.existsSync(candidate) && fs.statSync(candidate).isFile();
}

function collectIds(html) {
  return new Set([...html.matchAll(/\bid=["']([^"']+)["']/g)].map((match) => match[1]));
}

for (const pageName of pages) {
  const html = fs.readFileSync(path.join(root, pageName), "utf8");
  const title = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1]?.replace(/\s+/g, " ").trim() ?? "";
  const h1Count = [...html.matchAll(/<h1\b/gi)].length;
  const hasMain = /<main\b/i.test(html);
  const hasViewport = /<meta\s+name=["']viewport["']/i.test(html);
  const stylesheets = [...html.matchAll(/<link\b[^>]*href=["']([^"']+\.css(?:\?[^"']*)?)["'][^>]*>/gi)].map((m) => m[1]);
  const scripts = [...html.matchAll(/<script\b[^>]*src=["']([^"']+)["'][^>]*>/gi)].map((m) => m[1]);
  const ids = collectIds(html);
  const localRefs = [];

  for (const match of html.matchAll(/\b(?:href|src)=["']([^"'<>]+)["']/gi)) {
    const raw = match[1].trim();
    if (!raw || /^(?:https?:|mailto:|tel:|data:|javascript:|blob:|#)/i.test(raw)) {
      if (raw.startsWith("#") && raw.length > 1 && !ids.has(raw.slice(1))) {
        issues.push({ level: "warning", page: pageName, message: `Anchor not found in static HTML: ${raw}` });
      }
      continue;
    }
    let url;
    try { url = new URL(raw, `https://operalab.local/${pageName}`); }
    catch { issues.push({ level: "error", page: pageName, message: `Invalid local reference: ${raw}` }); continue; }
    if (url.origin !== "https://operalab.local") continue;
    const pathname = url.pathname === "/" ? "/index.html" : url.pathname;
    if (!existsLocal(pathname)) {
      issues.push({ level: "error", page: pageName, message: `Missing local file: ${raw}` });
    } else {
      localRefs.push(raw);
      const target = pathname.replace(/^\//, "");
      if (url.hash && knownHtml.has(target)) {
        const targetHtml = target === pageName ? html : fs.readFileSync(path.join(root, target), "utf8");
        const id = decodeURIComponent(url.hash.slice(1));
        const route = target === "index.html" && /^music-library\/([a-z0-9-]+)\/([1-9]\d*)\/([a-f0-9]{64})$/.exec(id);
        const validReader = route && collectIds(targetHtml).has("music-library") &&
          JSON.parse(fs.readFileSync("data/study/index.json","utf8")).editions.some(e =>
            e.id === route[1] && e.pages.length >= Number(route[2]) && e.sha256 === route[3]);
        if (!collectIds(targetHtml).has(id) && !validReader) {
          issues.push({ level: "warning", page: pageName, message: `Anchor target not found in ${target}: ${url.hash}` });
        }
      }
    }
  }

  if (!title) issues.push({ level: "error", page: pageName, message: "Missing document title" });
  if (h1Count !== 1) issues.push({ level: "error", page: pageName, message: `Expected one static H1; found ${h1Count}` });
  if (!hasMain) issues.push({ level: "error", page: pageName, message: "Missing main landmark" });
  if (!hasViewport) issues.push({ level: "warning", page: pageName, message: "Missing viewport meta" });

  results.push({
    page: pageName, title, h1Count, hasMain, hasViewport,
    stylesheetCount: stylesheets.length, scriptCount: scripts.length,
    localReferenceCount: localRefs.length, idCount: ids.size
  });
}

const cssFiles = [];
function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === ".git" || entry.name === "node_modules") continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else if (entry.isFile() && entry.name.endsWith(".css")) cssFiles.push(path.relative(root, full));
  }
}
walk(root);

const report = {
  scope: "static structure and local references only",
  pages: results,
  summary: {
    htmlPages: results.length,
    verificationFiles: htmlFiles.length - pages.length,
    cssFiles: cssFiles.length,
    stylesheetLoads: results.reduce((sum, page) => sum + page.stylesheetCount, 0),
    pagesMissingViewport: results.filter((page) => !page.hasViewport).map((page) => page.page),
    errors: issues.filter((item) => item.level === "error").length,
    warnings: issues.filter((item) => item.level === "warning").length
  },
  issues
};

if (process.argv.includes("--json")) {
  process.stdout.write(JSON.stringify(report, null, 2) + "\n");
} else {
  console.log(`OperaLab static design audit — ${report.summary.htmlPages} HTML pages, ${report.summary.cssFiles} CSS files, ${report.summary.stylesheetLoads} stylesheet loads`);
  for (const page of results) {
    console.log(`- ${page.page}: H1=${page.h1Count}, CSS=${page.stylesheetCount}, JS=${page.scriptCount}, local refs=${page.localReferenceCount}, viewport=${page.hasViewport ? "yes" : "no"}`);
  }
  for (const issue of issues) console.log(`[${issue.level.toUpperCase()}] ${issue.page}: ${issue.message}`);
  console.log(`Result: ${report.summary.errors} errors, ${report.summary.warnings} warnings. This is not a visual QA pass.`);
}

if (process.argv.includes("--check") && report.summary.errors > 0) process.exit(1);
