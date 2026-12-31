import { market } from './market.mjs';
import { getHome, editHome, editorHTML } from './home.mjs';
const SESSION_COOKIE = "__Host-opera_ops";
// Public newsletter signup. Keep this list in sync with the deployed site origin.
const PUBLIC_SITES = new Map([
  ["https://operalirico.github.io", "https://operalirico.github.io/Opera-Lirico/"],
  ["https://operalab.art", "https://operalab.art/"],
]);
const SUBSCRIBE_ORIGINS = new Set([
  ...PUBLIC_SITES.keys(),
  "https://www.operalirico.github.io",
  "http://localhost:8080",
  "http://127.0.0.1:8080",
]);
const VOICE_LABELS = {
  soprano: "女高音", mezzo_soprano: "女中音", contralto: "女低音",
  countertenor: "假声男高音", tenor: "男高音", baritone: "男中音", bass: "男低音",
  all_voices: "不限声部", unspecified: "声部未注明",
};
const subscribeAttempts = new Map();
const SESSION_TTL_SECONDS = 8 * 60 * 60;
const loginAttempts = new Map();

const PAGE = String.raw`<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Opera Lirico · 运营后台</title>
<style>
:root{color-scheme:light;--ink:#17231e;--muted:#66736c;--paper:#f4f1e8;--card:#fffdf8;--line:#ddd7c9;--green:#173d32;--gold:#98703d}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1080px;margin:0 auto;padding:36px 22px 60px}.top{display:flex;justify-content:space-between;align-items:center;gap:14px;margin-bottom:28px}
.brand{font:600 22px Georgia,serif}.sub{color:var(--muted);font-size:12px;letter-spacing:.12em}
h1{font:600 clamp(28px,5vw,42px) Georgia,serif;margin:8px 0 4px}.intro{color:var(--muted);margin:0 0 26px}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}.card{background:var(--card);border:1px solid var(--line);border-radius:15px;padding:19px;min-width:0}
.kicker{color:var(--gold);font-size:11px;letter-spacing:.13em}.value{font:600 34px Georgia,serif;margin:7px 0 2px}.hint{font-size:12px;color:var(--muted)}
.section{margin-top:22px}.section h2{font:600 22px Georgia,serif;margin:0 0 12px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:15px;padding:20px}
.bars{display:flex;align-items:end;gap:5px;height:150px;padding-top:12px}.bar-wrap{flex:1;min-width:0;display:flex;flex-direction:column;justify-content:end;align-items:center;height:100%;gap:5px}
.bar{width:100%;max-width:22px;min-height:2px;background:#557b6b;border-radius:4px 4px 0 0}.bar-label{font-size:9px;color:var(--muted);white-space:nowrap}
.drafts{display:grid;gap:0}.draft{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}.draft:last-child{border:0}
a{color:var(--green)}.draft small{display:block;color:var(--muted);font-size:11px}.empty,.error{color:var(--muted);padding:12px 0}.error{color:#9a3d32}
button{font:inherit;cursor:pointer;border:1px solid var(--line);border-radius:999px;padding:8px 14px;background:var(--card);color:var(--ink)}
button.primary{background:var(--green);border-color:var(--green);color:white}
.login{max-width:420px;margin:12vh auto;background:var(--card);border:1px solid var(--line);border-radius:18px;padding:28px}
input{width:100%;padding:12px 14px;border:1px solid var(--line);border-radius:10px;font:inherit;margin:10px 0 14px}
.notice{font-size:12px;color:var(--muted);margin-top:14px}.status{font-size:12px;color:var(--muted);margin:12px 0}
.socialQueue{display:grid;gap:16px}.socialCard{display:grid;grid-template-columns:minmax(180px,260px) minmax(0,1fr);gap:18px;padding:16px 0;border-bottom:1px solid var(--line)}.socialCard:last-child{border:0}
.socialImage{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:10px;background:#f5f0e5}.socialEditor{min-width:0}.socialEditor textarea{width:100%;min-height:210px;padding:12px;border:1px solid var(--line);border-radius:10px;font:14px/1.7 system-ui,sans-serif;resize:vertical;background:#fff}
.socialActions{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.socialMeta{font-size:12px;color:var(--muted);margin:4px 0 10px}.pill{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:2px 9px;font-size:11px;color:var(--green)}

.workflowList{display:grid;gap:0}.workflowRow{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:11px 0;border-bottom:1px solid var(--line)}.workflowRow:last-child{border:0}.workflowName{font-weight:600}.workflowMeta{font-size:11px;color:var(--muted)}.workflowBadge{font-size:11px;border:1px solid var(--line);border-radius:999px;padding:3px 9px;white-space:nowrap}.workflowBadge.success{color:#236347}.workflowBadge.failure{color:#a13c32}.workflowBadge.running{color:#8a652d}.workflowBadge.neutral{color:var(--muted)}
.coverageTableWrap{overflow-x:auto}.coverageTable{width:100%;border-collapse:collapse;min-width:1120px;font-size:13px}.coverageTable th,.coverageTable td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}.coverageTable th{color:var(--muted);font-weight:600}.coverageTable td.num{text-align:right;font-variant-numeric:tabular-nums}@media(max-width:620px){.socialCard{grid-template-columns:1fr}.socialImage{max-width:320px}.socialEditor textarea{min-height:180px}}
@media(max-width:760px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.top{align-items:flex-start}}
@media(max-width:420px){.grid{grid-template-columns:1fr 1fr}.card{padding:14px}.value{font-size:29px}}
</style></head><body>
<div id="loginView" class="login" hidden>
<div class="sub">OPERA LIRICO · PRIVATE</div><h1>运营后台</h1><p class="intro">请输入后台访问密码。</p>
<form id="loginForm"><label for="password">访问密码</label><input id="password" type="password" autocomplete="current-password" required><button class="primary" type="submit">登录</button></form>
<p id="loginError" class="error" role="alert"></p><p class="notice">仅授权人员可访问。此页面不会保存你的密码。</p>
</div>
<main id="appView" hidden>
<div class="top"><div><div class="brand">Opera Lirico</div><div class="sub">PRIVATE OPERATIONS DASHBOARD</div></div><div style="display:flex;gap:8px;align-items:center"><button id="refresh">刷新数据</button><button id="logout">退出登录</button></div></div>
<h1>运营概览</h1><p class="intro">网站访问与邮件订阅 · 数据实时读取，不保存订阅者个人邮箱</p>
<a href="/market" class="panel">经营周报 · 需求与机构</a>
<a href="/home" class="panel" style="display:flex;align-items:center;justify-content:space-between;gap:14px;text-decoration:none"><strong>编辑首页</strong><span>轮播图片、文案与广告 →</span></a>
<div id="status" class="status">正在读取数据…</div>
<section class="section" style="margin-top:0"><h2>自动化运行状态</h2><div class="panel"><p class="hint">最近 20 次 GitHub Actions 运行 · 失败会自动记录并提醒</p><div id="workflowRuns" class="workflowList"><div class="empty">正在读取运行记录…</div></div></div></section>
<section class="section" id="social"><h2>试镜与课程线索</h2><div class="panel" style="overflow-wrap:anywhere">
<p class="hint">下列内容仅供查阅。海报文字可能有误，日期和费用请对照主办方简章。</p>
<h3>读者投稿</h3><div id="privateTips" aria-live="polite"></div>
<details><summary style="cursor:pointer">Instagram 与 Facebook 公开检索 · 最多显示 60 条</summary>
<div id="publicSocial">等待本轮检索报告…</div></details></div></section>
<section class="section"><h2>意大利声乐信息源覆盖</h2><div class="panel">
 <div id="discoveryAction" role="status" aria-live="polite" style="overflow-wrap:anywhere;margin-bottom:20px">正在核对在招项目…</div>
 <div id="discoverySummary" class="grid"><div class="empty">正在读取覆盖率报告…</div></div>
 <div id="discoveryQuality" class="hint" role="status" aria-live="polite" style="margin:12px 0">等待覆盖率报告…</div>
 <div class="coverageTableWrap"><table id="discoveryRegions" class="coverageTable"></table></div>
</div></section>
<div class="grid">
<div class="card"><div class="kicker">PAGE VIEWS · 30 DAYS</div><div class="value" id="pageviews">—</div><div class="hint">过去 30 天页面浏览量</div></div>
<div class="card"><div class="kicker">VISITS · 30 DAYS</div><div class="value" id="visits">—</div><div class="hint">过去 30 天访问次数（Visits）</div></div>
<div class="card"><div class="kicker">ACTIVE SUBSCRIBERS</div><div class="value" id="subscribers">—</div><div class="hint">当前有效订阅者</div></div>
<div class="card"><div class="kicker">NEW · 7 DAYS</div><div class="value" id="newSubscribers">—</div><div class="hint">过去 7 天新增有效订阅</div></div>
</div>
<section class="section"><h2>网站访问趋势</h2><div class="panel"><div id="chart" class="bars"></div><div class="hint">按 Cloudflare 日期维度汇总。访问数据来自 Cloudflare Web Analytics。</div><div id="analyticsQuality" class="hint" role="status" aria-live="polite" style="margin-top:8px">等待统计结果…</div></div></section>
<section class="section"><h2>邮件草稿</h2><div class="panel"><div class="grid" style="grid-template-columns:repeat(2,minmax(0,1fr));margin-bottom:12px">
<div><div class="kicker">DRAFTS</div><div class="value" id="draftCount">—</div><div class="hint">Buttondown 中尚未发送的草稿</div></div>
<div><div class="kicker">NEWSLETTER</div><div class="value" style="font-size:20px;margin-top:13px">Opera Lirico Weekly</div><div class="hint"><a href="https://buttondown.com/wl19971007" target="_blank" rel="noopener noreferrer">打开 Buttondown ↗</a></div></div>
</div><div id="voiceBreakdown" class="hint">声部分布：暂无带声部信息的订阅者</div><div id="drafts" class="drafts"><div class="empty">正在读取草稿…</div></div></div></section>
<section class="section"><h2>社交媒体内容审核</h2><div class="panel">
<p class="hint">自动生成的中文图片与文案会先进入这里。保存修改或审核通过都不会自动发布到社交平台。</p>
<div id="contentQueue" class="socialQueue"><div class="empty">正在读取内容草稿…</div></div>
</div></section>
<section class="section"><h2>自动信息发布</h2><div class="panel">
<p class="hint">大师班、比赛、Academy 与歌剧院声乐机会由系统自动监测主办方官方页面。确认存在明确的声乐活动及有效日期/报名信息后，自动去重、收录并部署；无需逐条人工审核。字段不明确时保留“以官方公告为准”，第三方线索不会直接作为官方活动发布。</p>
</div></section>
<p class="notice">安全说明：访问统计、订阅汇总和社交媒体草稿均受后台登录保护；邮件仅在管理员启用发送开关并完成正文预览、二次确认后才可人工提交，定时任务只创建草稿。</p>
</main>
<script>
const $=id=>document.getElementById(id);
function showLogin(){ $("loginView").hidden=false; $("appView").hidden=true; }
function showApp(){ if(["/home","/market"].includes(location.pathname)){location.replace(location.pathname);return;} $("loginView").hidden=true; $("appView").hidden=false; }
function fmt(v){return Number(v||0).toLocaleString("zh-CN")}
$("loginForm").addEventListener("submit",async e=>{
 e.preventDefault();$("loginError").textContent="";
 try{const r=await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({password:$("password").value})});
 if(!r.ok)throw new Error("密码不正确，或登录暂时受限。");$("password").value="";showApp();loadData();}
 catch(err){$("loginError").textContent=err.message;}
});
$("logout").addEventListener("click",async()=>{await fetch("/api/logout",{method:"POST"});showLogin();});
$("refresh").addEventListener("click",loadData);
function drawChart(days){
 const root=$("chart");root.replaceChildren();
 const max=Math.max(1,...days.map(x=>x.pageviews||0));
 days.forEach((d,i)=>{const w=document.createElement("div");w.className="bar-wrap";
 const b=document.createElement("div");b.className="bar";b.style.height=Math.max(2,(d.pageviews/max)*100)+"%";b.title=d.date+": "+fmt(d.pageviews);
 const l=document.createElement("div");l.className="bar-label";l.textContent=(i%5===0||i===days.length-1)?d.date.slice(5):"";
 w.append(b,l);root.append(w);});
}
function renderDrafts(items){
 const root=$("drafts");root.replaceChildren();
 if(!items.length){const p=document.createElement("div");p.className="empty";p.textContent="目前没有待审核草稿。";root.append(p);return;}
 items.forEach(item=>{
  const row=document.createElement("article");row.className="draft";row.style.alignItems="flex-start";
  const content=document.createElement("div");content.style.flex="1";content.style.minWidth="0";
  const title=document.createElement("strong");title.textContent=item.subject||"（无标题）";content.append(title);
  const small=document.createElement("small");small.textContent=[item.created,item.slug].filter(Boolean).join(" · ");content.append(small);
  const preview=document.createElement("details");preview.style.marginTop="9px";
  const summary=document.createElement("summary");summary.textContent="查看邮件正文预览";summary.style.cursor="pointer";preview.append(summary);
  const frame=document.createElement("iframe");frame.title="邮件正文预览";frame.setAttribute("sandbox","");frame.style.cssText="width:100%;height:460px;border:1px solid var(--line);border-radius:9px;background:white;margin-top:10px";
  frame.srcdoc="<p style='font:14px system-ui;padding:16px;color:#66736c'>展开后加载预览…</p>";preview.append(frame);
  let loaded=false;preview.addEventListener("toggle",async()=>{if(!preview.open||loaded)return;loaded=true;try{const r=await fetch("/api/newsletter/drafts/"+encodeURIComponent(item.id),{cache:"no-store"});if(!r.ok)throw new Error("邮件预览读取失败");const d=await r.json();frame.srcdoc=d.body||"<p>（邮件正文为空）</p>";}catch(err){frame.srcdoc="<p style='font:14px system-ui;padding:16px;color:#9a3d32'>"+String(err.message).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))+"</p>";loaded=false;}});
  content.append(preview);row.append(content);
  const actions=document.createElement("div");actions.style.cssText="display:flex;flex-direction:column;gap:8px;min-width:112px";
  const send=document.createElement("button");send.className="primary";send.textContent="审核并发送";send.disabled=item.send_enabled!==true;
  send.title=send.disabled?"发送功能尚未在 Worker 环境中启用":"发送给当前订阅者，请先检查正文预览";
  send.addEventListener("click",async()=>{
   if(!window.confirm("确认发送这封邮件给 Opera Lirico Weekly 的当前有效订阅者（约 "+$("subscribers").textContent+" 人）？发送后将无法撤回。"))return;
   send.disabled=true;send.textContent="正在发送…";
   try{const r=await fetch("/api/newsletter/drafts/"+encodeURIComponent(item.id)+"/send",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({confirm:true})});const d=await r.json().catch(()=>({}));
    if(!r.ok)throw new Error(d.error==="sending_disabled"?"发送功能尚未启用，请检查 Worker 配置。":(d.message||d.error||"发送失败"));
    send.textContent="已提交发送";small.textContent+=" · "+(d.status||"已进入发送队列");await loadData();
   }catch(err){send.disabled=false;send.textContent=err.message;}
  });
  actions.append(send);row.append(actions);root.append(row);
 });
}
function renderWorkflowRuns(items){
 const root=$("workflowRuns");root.replaceChildren();
 if(!items.length){const p=document.createElement("div");p.className="empty";p.textContent="暂时没有可显示的运行记录。";root.append(p);return;}
 items.forEach(item=>{
  const row=document.createElement("div");row.className="workflowRow";
  const left=document.createElement("div");
  const name=document.createElement("div");name.className="workflowName";name.textContent=item.name||"未命名工作流";left.append(name);
  const meta=document.createElement("div");meta.className="workflowMeta";meta.textContent=[item.event,item.branch,item.created_at?new Date(item.created_at).toLocaleString("zh-CN"):""].filter(Boolean).join(" · ");left.append(meta);
  const status=document.createElement("span");status.className="workflowBadge "+(item.conclusion==="success"?"success":item.conclusion==="failure"?"failure":item.status==="in_progress"?"running":"neutral");
  status.textContent=item.conclusion==="success"?"成功":item.conclusion==="failure"?"失败":item.conclusion==="cancelled"?"已取消":item.status==="in_progress"?"运行中":"排队中";
  const link=document.createElement("a");
  try{const u=new URL(item.html_url);if(u.hostname==="github.com"&&u.pathname.startsWith("/OperaLirico/Opera-Lirico/actions/runs/")){link.href=u.href;link.target="_blank";link.rel="noopener noreferrer";link.textContent="查看 ↗";}else link.textContent="";}catch{link.textContent="";}
  const right=document.createElement("div");right.style.display="flex";right.style.alignItems="center";right.style.gap="8px";right.append(status);if(link.href)right.append(link);
  row.append(left,right);root.append(row);
 });
}
function renderDiscoveryAction(data){
 const panel=$("discoveryAction");
 panel.replaceChildren();
 const summary=data.national_summary||{};
 const watch=data.watch||{};
 const missing=summary.monitored_domains_without_reads||[];
 const batch=data.queue?.last_batch||{};
 const rows=watch.records||[];
 const urgent=rows.filter(x=>x.urgent);
 const conflicts=rows.filter(x=>x.hold);
 const errors=rows.filter(x=>!x.hold&&x.issues?.length);
 function add(parent,tag,text){
  const node=document.createElement(tag);node.textContent=text;parent.append(node);return node;
 }
 function section(label,open=false){
  const block=add(panel,"details","");block.open=open;
  block.style.cssText="margin:12px 0;padding:12px 0;border-top:1px solid #8884";
  const title=add(block,"summary",label);title.style.cursor="pointer";
  return block;
 }
 function link(parent,url,text){
  try{
   const u=new URL(url);
   if(u.protocol!=="https:"&&u.protocol!=="http:")return;
   const a=add(parent,"a",text+" ↗");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";a.style.marginRight="12px";
  }catch{}
 }
 function record(parent,x){
  const line=add(parent,"p","");line.style.lineHeight="1.8";
  add(line,"strong",(x.urgent?"7 天内截止 · ":"")+x.name);
  add(line,"div",x.issues.join(" · ")||"本次未发现明显变化");
  if(x.last_success)add(line,"div","上次成功读取 "+new Date(x.last_success).toLocaleString("zh-CN")).className="hint";
  for(const entry of x.evidence||[]){
   const source=add(line,"div","");source.className="hint";
   link(source,entry.url,entry.url.toLowerCase().includes(".pdf")?"简章":"官网");
   const text=[];
   if(entry.error)text.push("暂未读到原文");
   if(entry.verified_page)text.push("已核对简章第 "+entry.verified_page+" 页");
   else if(entry.scan)text.push("扫描件，需对照原文");
   if(entry.dates?.length)text.push((entry.verified_page?"报名截止 ":"识别日期 ")+entry.dates.join("、"));
   if(entry.fees?.length)text.push("识别费用 €"+entry.fees.join(" / €"));
   add(source,"span",text.join(" · "));
  }
 }
 if(!watch.generated_at){add(panel,"p","等待首次项目复查，暂不能判断是否有变化。");return;}
 if(Date.now()-Date.parse(watch.generated_at)>48*3600000)add(panel,"strong","复查报告已超过两天，请查看上方自动化运行状态。");
 add(panel,"h3","需要核对 "+conflicts.length+" 项 · 访问或识别异常 "+errors.length+" 项");
 add(panel,"p","上次运行 "+new Date(watch.generated_at).toLocaleString("zh-CN")+"，监测 "+rows.length+" 项。最近一次采集读到 "+(batch.pages_read||0)+" / "+(batch.pages_checked||0)+" 页，其中新读到候选页 "+(batch.new_reads||0)+" 个。");
 if(conflicts.length){
  const block=section("优先处理 · 核对变动后再更新公告",true);
  add(block,"div","识别到可能的日期、费用或取消信息，已暂停相关原文的自动改写。请逐项打开原文确认。").className="hint";
  conflicts.forEach(x=>record(block,x));
 }
 if(urgent.length){const block=section("7 天内截止 · "+urgent.length+" 项");urgent.forEach(x=>record(block,x));}
 if(errors.length){const block=section("等待重试或人工核对 · "+errors.length+" 项",errors.some(x=>x.urgent));errors.forEach(x=>record(block,x));}
 const scans=data.queue?.scans||[];
 if(scans.length){
  const block=section("声乐相关扫描件 · 待核对 "+summary.ocr_pending_review+" 份");
  add(block,"div","最多列出最近 25 份。识别结果不会直接发布。").className="hint";
  for(const x of scans){const line=add(block,"p","");link(line,x.url,x.domain);add(line,"span",x.ocr?"已识别 · "+x.comparison+" "+(x.dates||[]).join("、"):"未提取到正文");}
 }
 const block=section("未读到的官网 "+missing.length+" 个 · 查看访问问题");
 for(const domain of missing)add(block,"div",domain);
 for(const e of data.queue?.errors||[]){const line=add(block,"p","");link(line,e.url,"查看失败页面");add(line,"span",e.error);}
 const queue=data.queue?.pending||{};
 add(panel,"p","暂缓处理 · 往年资料 "+(queue.historic||0)+"、器乐 "+(queue.instrumental||0)+"、名单及行政文件 "+(queue.results_or_admin||0)+"、重复链接 "+(queue.duplicate||0)+"。保留原始记录，定期抽查。").className="hint";
}

const socialLabels={session:"同一期，官网已列截止日",reference:"非招募信息",candidate:"找到相关官网公告",change:"延期或取消",conflict:"与简章有出入",ambiguous:"涉及多期或多个日期",past:"往期",
  incomplete:"缺少截止日证据",unmatched:"未找到对应简章",matched:"已收录，截止日相符",link_only:"只有链接"};
function socialLine(parent, tag, content) {
  const line=document.createElement(tag);line.textContent=content;parent.appendChild(line);return line;
}
function socialLink(parent, url, label) {
  try {
    const link=new URL(url);
    if(link.protocol!=="https:"||link.username||link.password)return;
    const a=socialLine(parent,"a",label); a.href=link.href;a.target="_blank";a.rel="noreferrer noopener";
    a.style.marginRight="16px";
  }catch{}
}
function socialRow(parent, tip, data) {
  const row=socialLine(parent,"details","");row.style.cssText="padding:12px 0;border-top:1px solid #e4deda";
  const name=tip?.text||tip?.ocr||data.title||tip?.url||(tip?.has_poster?"海报":"未读出海报文字");
  const summary=socialLine(row,"summary",(socialLabels[data.status]||"新投稿")+" · "+name.slice(0,115));
  summary.style.cursor="pointer";
  if(tip){
    socialLine(row,"p",new Date(tip.created).toLocaleString("zh-CN")+" 收到"+(tip.checked?" · 上次核对 "+new Date(tip.checked).toLocaleString("zh-CN"):""));
    if(tip.text)socialLine(row,"p",tip.text);
    if(tip.ocr)socialLine(row,"p","海报文字 · "+tip.ocr);
    if(tip.has_poster){
      const show=socialLine(row,"button","查看海报");
      show.onclick=async()=>{
        const r=await fetch("/api/social/inbox/"+tip.id,{cache:"no-store"});
        const image=r.ok&&(await r.json()).poster;
        if(!image){show.textContent="暂无原图";return;}
        const img=socialLine(row,"img","");img.alt="投稿海报";img.src="data:image/jpeg;base64,"+image;
        img.style.cssText="display:block;max-width:100%";show.remove();
      };
    }
  }else socialLine(row,"p",(data.posted?data.posted+" · ":"")+data.title);
  const facts=[["截止",data.deadlines],["其他日期",data.dates],["声部",data.voices],["金额 (€)",data.fees]];
  socialLine(row,"p",facts.filter(x=>x[1]?.length).map(x=>x[0]+" "+x[1].join("、")).join(" · ")||"原文中没有明确的日期、声部或金额。");
  for(const [site,url] of Object.entries(data.links||{})) socialLink(row,url,site==="instagram"?"Instagram":"Facebook");
  if(tip?.url)socialLink(row,tip.url,"查看原帖");
  if(data.official_deadline)socialLine(row,"p",(data.official_title||"主办方公告")+" · 官网报名截止 "+data.official_deadline);
  if(data.official_url)socialLink(row,data.official_url,"对照官网");
  if(tip){
    const remove=socialLine(row,"button","删除投稿");
    remove.onclick=async()=>{
      if(!confirm("删除这条投稿和所附海报？"))return;
      const r=await fetch("/api/social/inbox/"+tip.id,{method:"DELETE"});
      if(r.ok)row.remove();else remove.textContent="删除失败，请刷新";
    };
  }
}
function renderSocial(data) {
  const box=$("publicSocial");if(!box||!data)return;
  box.replaceChildren();
  const summary=["instagram","facebook"].map(site=>(site==="instagram"?"Instagram":"Facebook")+" "+(data.profiles[site]||0)+" 个账号 · "+(data.raw[site]||0)+" 条线索");
  socialLine(box,"p",summary.join("　")+"　合并 "+data.duplicates+" 条重复消息，排除 "+(data.counts.past||0)+" 条往期消息、"+(data.counts.reference||0)+" 条非招募信息。");
  socialLine(box,"p","本轮完成 "+data.queries.length+" 组检索"+(data.failed.length?"，失败 "+data.failed.length+" 组。":"。"));
  for(const dataRow of data.items)socialRow(box,null,dataRow);
}
async function loadSocialTips(cursor="") {
  const box=$("privateTips");if(!box)return;
  if(!cursor)box.replaceChildren();
  try{
    const r=await fetch("/api/social/inbox?cursor="+encodeURIComponent(cursor),{cache:"no-store"});
    if(!r.ok)throw Error();
    const d=await r.json();
    if(!cursor&&!d.items.length)socialLine(box,"p","还没有收到投稿。");
    for(const tip of d.items)socialRow(box,tip,tip.analysis||{});
    if(d.next){const more=socialLine(box,"button","继续查看");more.onclick=()=>{more.remove();loadSocialTips(d.next);};}
  }catch{socialLine(box,"p","暂时无法读取投稿，请刷新重试。");}
}
function renderDiscoveryCoverage(data){
 renderSocial(data.social);
 renderDiscoveryAction(data);
 const summary=data.national_summary||{};
 const root=$("discoverySummary");root.replaceChildren();
 const metrics=[
  ["已读取官网",summary.monitored_domains_read,"含首页，可读取不代表已收齐公告"],
  ["已读到候选页的官网",summary.monitored_domains_with_details,"排除仅监控的目录入口"],
  ["待优先读取",data.queue?.pending?.active,"已排除重复和低优先级链接"],
  ["已读取候选页",summary.candidate_urls_read,"累计读取成功，不等于已经核实"],
  ["音乐学院",summary.mur_institution_seeds,"教育部名录覆盖 20 个大区"],
  ["音乐机构网络",summary.music_network_seeds,"AIAM / 歌剧及音乐组织"],
  ["已监控官网域名",summary.official_sites_checked,"来源已进入官网监控队列"],
  ["官方候选页面",summary.official_candidate_pages,"含官网栏目、站点地图和订阅源"],
  ["已读取页面",summary.official_pages_reviewed,"程序已成功读取"],
  ["潜在声乐机会",summary.official_vocal_opportunity_candidates,"等待官方信息验证与自动发布规则匹配"],
  ["发现的 PDF 链接",summary.official_pdf_link_candidates,"从官方公告页发现"],
  ["关联声乐公告",summary.official_related_announcement_candidates,"从官方页面正文链接中发现"],
  ["AIAM 资料页已检查",summary.aiam_member_profiles_scanned,"共 "+fmt(summary.aiam_member_profiles_available)+" 个资料页；待检查 "+fmt(summary.aiam_member_profiles_pending)],
  ["识别到报名截止日",summary.official_pages_with_application_deadline,"已区分报名截止与活动日期"],
  ["识别到活动日期",summary.official_pages_with_classified_event_dates,"来自官方页面日期语义分析"],
  ["AIAM 已验证官网",summary.aiam_official_websites_verified,"经机构身份匹配验证"]
 ];
 metrics.forEach(([label,value,note])=>{
  const card=document.createElement("article");card.className="card";
  const kicker=document.createElement("div");kicker.className="kicker";kicker.textContent=label;
  const number=document.createElement("div");number.className="value";number.textContent=fmt(value);
  const hint=document.createElement("div");hint.className="hint";hint.textContent=note;
  card.append(kicker,number,hint);root.append(card);
 });
 const table=$("discoveryRegions");table.replaceChildren();
 const columns=[
  ["大区","region"],["学院","mur_institution_seeds"],["机构名单","music_network_seeds"],
  ["监控官网","official_sites_monitored"],["候选页面","official_candidate_pages"],
  ["已读取","official_pages_reviewed"],["PDF 链接","official_pdf_link_candidates"],
  ["关联公告","official_related_announcement_candidates"],["潜在机会","official_vocal_opportunity_candidates"],["含报名截止日","official_pages_with_application_deadline"],
  ["含活动日期","official_pages_with_classified_event_dates"],["已定位线索","located_discovery_leads"]
 ];
 const thead=document.createElement("thead"),headRow=document.createElement("tr");
 columns.forEach(([label])=>{const th=document.createElement("th");th.textContent=label;headRow.append(th);});
 thead.append(headRow);table.append(thead);
 const tbody=document.createElement("tbody");
 (data.regions||[]).forEach(region=>{
  const row=document.createElement("tr");
  columns.forEach(([label,key],index)=>{
   const cell=document.createElement("td");cell.textContent=index===0?String(region[key]||""):fmt(region[key]);
   if(index>0)cell.className="num";
   row.append(cell);
  });
  tbody.append(row);
 });
 table.append(tbody);
 const refreshStatus=summary.aiam_directory_refresh_status==="success"?"正常":summary.aiam_directory_refresh_status==="stale_cache_retained"?"本次刷新失败，继续使用缓存目录":"未知";
 const lastRefresh=summary.aiam_directory_last_success_at?new Date(summary.aiam_directory_last_success_at).toLocaleString("zh-CN"):"未知";
 $("discoveryQuality").textContent="报告更新于 "+(data.generated_at?new Date(data.generated_at).toLocaleString("zh-CN"):"未知时间")+"。AIAM目录刷新："+refreshStatus+"（最近成功："+lastRefresh+"）。统计的是已知机构名单和已发现页面，不代表意大利全部信息源；潜在机会不是已核实、可报名的机会。";
}
async function loadDiscoveryCoverage(){
 const root=$("discoverySummary");
 try{
  const r=await fetch("/api/discovery/coverage",{cache:"no-store"});
  if(r.status===401){showLogin();return;}
  if(!r.ok)throw new Error("覆盖率报告暂时不可用");
  renderDiscoveryCoverage(await r.json());
 }catch(err){
  $("discoveryAction").textContent="复查结果暂时不可用，请刷新重试。";
  root.textContent="覆盖率报告暂时不可用："+String(err.message||"读取失败");
  $("discoveryRegions").replaceChildren();
 }
}
async function loadWorkflowRuns(){
 const root=$("workflowRuns");root.textContent="正在读取运行记录…";
 try{const r=await fetch("/api/workflows",{cache:"no-store"});if(r.status===401){showLogin();return;}if(!r.ok)throw new Error("运行记录读取失败");const d=await r.json();renderWorkflowRuns(d.runs||[]);}
 catch(err){root.textContent="自动化运行记录暂时不可用，请稍后刷新。";}
}
async function loadContentQueue(){
 const root=$("contentQueue");root.textContent="正在读取内容草稿…";
 try{
  const r=await fetch("/api/content/drafts",{cache:"no-store"});
  if(r.status===401){showLogin();return;}
  if(!r.ok)throw new Error("内容草稿读取失败");
  const d=await r.json();root.replaceChildren();
  const items=(d.items||[]).filter(item=>item.status!=="archived");
  if(!items.length){const p=document.createElement("div");p.className="empty";p.textContent="目前没有待审核内容。";root.append(p);return;}
  items.forEach(item=>{
   const card=document.createElement("article");card.className="socialCard";
   const image=document.createElement("img");image.className="socialImage";image.alt=item.title||"社交媒体图片";image.src="data:image/png;base64,"+item.image_base64;
   const editor=document.createElement("div");editor.className="socialEditor";
   const heading=document.createElement("strong");heading.textContent=item.title||"未命名内容";editor.append(heading);
   const meta=document.createElement("div");meta.className="socialMeta";meta.textContent=(item.category||"音乐机会")+" · "+({approved:"已审核，待手动发布",needs_changes:"需要修改",published:"已发布",pending_review:"待审核"}[item.status]||"待审核");editor.append(meta);
   const link=document.createElement("a");link.href=item.source_url;link.target="_blank";link.rel="noopener noreferrer";link.textContent="打开官方来源 ↗";editor.append(link);
   if(item.application_url&&item.application_url!==item.source_url){
    const apply=document.createElement("a");apply.href=item.application_url;apply.target="_blank";
    apply.rel="noopener noreferrer";apply.textContent="报名入口 ↗";editor.append(apply);
   }
   if(item.status==="pending_review"&&item.review?.reasons?.length){
    const note=document.createElement("p");note.className="socialMeta";note.textContent=item.review.reasons.join(" · ");editor.append(note);
   }
   const area=document.createElement("textarea");area.value=item.caption||"";area.setAttribute("aria-label","社交媒体文案");editor.append(area);
   const actions=document.createElement("div");actions.className="socialActions";
   const save=document.createElement("button");save.textContent="保存文案";save.addEventListener("click",()=>updateDraft(item.id,{caption:area.value,status:"pending_review"},save));
   const approve=document.createElement("button");approve.className="primary";approve.textContent="审核通过";approve.addEventListener("click",()=>updateDraft(item.id,{caption:area.value,status:"approved"},approve));
   const revise=document.createElement("button");revise.textContent="需要修改";revise.addEventListener("click",()=>updateDraft(item.id,{caption:area.value,status:"needs_changes"},revise));
   const published=document.createElement("button");published.textContent="标记已发布";published.addEventListener("click",()=>updateDraft(item.id,{caption:area.value,status:"published"},published));
   actions.append(save,approve,revise,published);editor.append(actions);card.append(image,editor);root.append(card);
  });
 }catch(err){root.textContent=err.message;}
}
async function updateDraft(id,payload,button){
 const old=button.textContent;button.disabled=true;button.textContent="保存中…";
 try{const r=await fetch("/api/content/drafts/"+encodeURIComponent(id),{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
 if(!r.ok)throw new Error("保存失败，请刷新后重试");await loadContentQueue();
 }catch(err){button.textContent=err.message;button.disabled=false;return;}button.textContent=old;button.disabled=false;
}
async function loadData(){
 $("status").textContent="正在更新数据…";
 try{
  const r=await fetch("/api/data",{cache:"no-store"});if(r.status===401){showLogin();return;}if(!r.ok)throw new Error("数据读取失败");
  const d=await r.json();
  if(d.cloudflare&&d.cloudflare.ok){
   const hasEvents=d.cloudflare.has_events===true;
   $("pageviews").textContent=hasEvents?fmt(d.cloudflare.pageviews):"—";
   $("visits").textContent=hasEvents?fmt(d.cloudflare.visits):"—";
   drawChart(d.cloudflare.days||[]);
   if($("analyticsQuality")) $("analyticsQuality").textContent=hasEvents
    ?"统计查询成功 · "+fmt(d.cloudflare.event_rows)+" 条日期记录 · 最近事件："+d.cloudflare.latest_event_date+" · 查询区间："+d.cloudflare.query_window.start+" 至 "+d.cloudflare.query_window.end
    :"Cloudflare API 查询成功，但没有返回事件记录。暂不能判断是零访问还是 Beacon 尚未上报；指标暂不显示为 0。";
  } else {
   $("pageviews").textContent="—";$("visits").textContent="—";
   if($("analyticsQuality")) $("analyticsQuality").textContent="统计不可用："+(d.cloudflare?.error||"未知错误");
  }
  if(d.buttondown&&d.buttondown.ok){$("subscribers").textContent=fmt(d.buttondown.active_subscribers);$("newSubscribers").textContent=fmt(d.buttondown.new_subscribers_7d);$("draftCount").textContent=fmt(d.buttondown.draft_count);renderDrafts(d.buttondown.drafts||[]);
   const vb=d.buttondown.voice_breakdown||[];
   if($("voiceBreakdown")) $("voiceBreakdown").textContent=vb.length?"声部分布："+vb.filter(v=>v.voice!=="unspecified").map(v=>v.label+" "+fmt(v.count)).join(" · ")+(vb.find(v=>v.voice==="unspecified")?" · 未填写声部 "+fmt(vb.find(v=>v.voice==="unspecified").count):""):"声部分布：暂无带声部信息的订阅者";}
  else{$("subscribers").textContent="—";$("newSubscribers").textContent="—";$("draftCount").textContent="—";$("drafts").textContent="Buttondown 数据暂时不可用。";if($("voiceBreakdown"))$("voiceBreakdown").textContent="声部分布：暂无数据";}
  const issues=[];if(!d.cloudflare?.ok)issues.push("Cloudflare："+(d.cloudflare?.error||"不可用"));else if(d.cloudflare.has_events!==true)issues.push("Cloudflare：查询成功但暂无事件记录");if(!d.buttondown?.ok)issues.push("Buttondown："+(d.buttondown?.error||"不可用"));
  loadContentQueue();
  loadWorkflowRuns();
  loadDiscoveryCoverage();
  loadSocialTips();
  $("status").textContent=(issues.length?issues.join("；"):"两项数据源均已连接")+" · 更新于 "+new Date(d.generated_at).toLocaleString("zh-CN");
 }catch(err){$("status").textContent=err.message;}
}
(async()=>{try{const r=await fetch("/api/session");if(r.ok){showApp();loadData();}else showLogin();}catch(e){showLogin();}})();
</script></body></html>`;

function response(body, status = 200, extra = {}) {
  return new Response(body, { status, headers: {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store, max-age=0",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    ...extra
  }});
}
function json(data, status = 200, extra = {}) {
  return new Response(JSON.stringify(data), { status, headers: {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store, max-age=0",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    ...extra
  }});
}
function corsHeaders(origin) {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "600",
    "Vary": "Origin",
  };
}
function allowedOrigin(request) {
  const origin = request.headers.get("Origin");
  if (!origin) return "";           // non-browser client (curl, tests)
  return SUBSCRIBE_ORIGINS.has(origin) ? origin : null;
}
function corsJson(data, status, origin) {
  return json(data, status, origin ? corsHeaders(origin) : {});
}
async function createSubscriber(env, { email, voice, ip, origin }) {
  const payload = {
    email_address: email,
    type: "unactivated",
    metadata: {
      voice,
      voice_label: VOICE_LABELS[voice] || voice,
      consent: true,
      consent_at: new Date().toISOString(),
      source: "site:newsletter-form",
      locale: "zh-CN",
    },
    notes: "通过网站订阅表单提交，含声部与同意记录",
    referrer_url: PUBLIC_SITES.get(origin) || PUBLIC_SITES.get("https://operalirico.github.io"),
  };
  if (ip) payload.ip_address = ip;
  const response = await fetch("https://api.buttondown.com/v1/subscribers", {
    method: "POST",
    headers: {
      Authorization: "Token " + env.BUTTONDOWN_API_KEY,
      "Content-Type": "application/json",
      // Merge instead of fail when someone resubmits with another voice part.
      "X-Buttondown-Collision-Behavior": "add",
    },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(15000),
  });
  return response.status;
}
function constantTimeEqual(a, b) {  if (typeof a !== "string" || typeof b !== "string") return false;
  let diff = a.length ^ b.length;
  const n = Math.max(a.length, b.length);
  for (let i = 0; i < n; i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}
function b64url(bytes) {
  let binary = "";
  new Uint8Array(bytes).forEach(x => binary += String.fromCharCode(x));
  return btoa(binary).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
}
async function signature(timestamp, secret) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64url(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode("opera-ops:" + timestamp)));
}
async function validSession(request, secret) {
  if (!secret || secret.length < 32) return false;
  const raw = request.headers.get("Cookie") || "";
  const found = raw.split(";").map(x => x.trim()).find(x => x.startsWith(SESSION_COOKIE + "="));
  if (!found) return false;
  let value;
  try { value = decodeURIComponent(found.slice(SESSION_COOKIE.length + 1)); } catch { return false; }
  const parts = value.split(".");
  if (parts.length !== 2 || !/^\d{13}$/.test(parts[0])) return false;
  const age = Date.now() - Number(parts[0]);
  if (age < 0 || age > SESSION_TTL_SECONDS * 1000) return false;
  return constantTimeEqual(parts[1], await signature(parts[0], secret));
}
function cookie(value, maxAge) {
  return SESSION_COOKIE + "=" + value + "; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=" + maxAge;
}
function sameOrigin(request) {
  const origin = request.headers.get("Origin");
  return !!origin && origin === new URL(request.url).origin;
}
async function fetchJson(url, headers = {}) {
  const r = await fetch(url, { headers: { Accept: "application/json", ...headers }, signal: AbortSignal.timeout(20000) });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error("API returned HTTP " + r.status);
  return body;
}
async function getCloudflare(env) {
  if (!env.CF_ACCOUNT_ID || !env.CF_ANALYTICS_API_TOKEN || !env.CF_WEB_ANALYTICS_SITE_TAG) {
    throw new Error("Cloudflare 配置不完整：需要 Account ID、Analytics Token 和 Web Analytics Site Tag");
  }
  const start = new Date(Date.now() - 29 * 86400000).toISOString().slice(0, 10);
  const end = new Date().toISOString().slice(0, 10);
  // Aggregate by date only; siteTag scopes the dataset and avoids host-level row duplication.
  const q = 'query { viewer { accounts(filter: { accountTag: "' + env.CF_ACCOUNT_ID + '" }) { rumPageloadEventsAdaptiveGroups(limit: 1000, filter: { siteTag: "' + env.CF_WEB_ANALYTICS_SITE_TAG + '", date_geq: "' + start + '", date_leq: "' + end + '" }) { count sum { visits } dimensions { date } } } } }';
  const r = await fetch("https://api.cloudflare.com/client/v4/graphql", {
    method: "POST",
    headers: { Authorization: "Bearer " + env.CF_ANALYTICS_API_TOKEN, "Content-Type": "application/json" },
    body: JSON.stringify({ query: q }),
    signal: AbortSignal.timeout(20000)
  });
  const body = await r.json().catch(() => ({}));
  if (!r.ok || body.errors?.length) throw new Error("Cloudflare Analytics API query failed");
  const rows = body.data?.viewer?.accounts?.[0]?.rumPageloadEventsAdaptiveGroups;
  if (!Array.isArray(rows)) throw new Error("Cloudflare returned no analytics dataset");
  if (rows.length >= 1000) throw new Error("Cloudflare returned the maximum 1,000 groups; totals may be incomplete");
  const map = new Map();
  for (const row of rows) {
    const date = row.dimensions?.date;
    if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error("Cloudflare returned an invalid date dimension");
    const pageviews = Number(row.count);
    const visits = Number(row.sum?.visits ?? 0);
    if (!Number.isFinite(pageviews) || pageviews < 0 || !Number.isFinite(visits) || visits < 0) {
      throw new Error("Cloudflare returned invalid analytics values");
    }
    map.set(date, { date, pageviews, visits });
  }
  const days = [];
  const cursor = new Date(start + "T12:00:00Z");
  const last = new Date(end + "T12:00:00Z");
  while (cursor <= last) {
    const date = cursor.toISOString().slice(0, 10);
    days.push(map.get(date) || { date, pageviews: 0, visits: 0 });
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  const pageviews = days.reduce((sum, day) => sum + day.pageviews, 0);
  const visits = days.reduce((sum, day) => sum + day.visits, 0);
  return { pageviews, visits, days, event_rows: rows.length, has_events: pageviews > 0,
    latest_event_date: days.filter(day => day.pageviews > 0).at(-1)?.date || null,
    query_window: { start, end } };
}
async function getButtondown(env) {
  if (!env.BUTTONDOWN_API_KEY) throw new Error("简报统计未配置");
  const headers = { Authorization: "Token " + env.BUTTONDOWN_API_KEY };
  let url = "https://api.buttondown.com/v1/subscribers";
  let active = 0, new7 = 0, pages = 0;
  const voiceCounts = new Map();
  const since = Date.now() - 7 * 86400000;
  while (url && pages++ < 100) {
    const parsed = new URL(url, "https://api.buttondown.com");
    if (parsed.protocol !== "https:" || parsed.hostname !== "api.buttondown.com") throw new Error("Unexpected Buttondown pagination URL");
    const page = await fetchJson(parsed.toString(), headers);
    for (const s of (page.results || [])) {
      const type = s.type || s.subscriber_type || "";
      const isActive = ["regular", "premium", "gifted", "trialed", "churning", "churned", "paused", "past_due"].includes(type);
      if (isActive) {
        active++;
        const created = Date.parse(s.creation_date || "");
        if (Number.isFinite(created) && created >= since) new7++;
        // Voice part is stored in subscriber metadata; unset means the subscriber joined
        // before the segmented form existed.
        const voice = String((s.metadata && s.metadata.voice) || "unspecified");
        voiceCounts.set(voice, (voiceCounts.get(voice) || 0) + 1);
      }
    }
    url = page.next || null;
  }
  if (url) throw new Error("Buttondown subscriber pagination limit reached");
  let emailUrl = "https://api.buttondown.com/v1/emails?status=draft&excluded_fields=body";
  let draftCount = 0, emailPages = 0;
  const drafts = [];
  while (emailUrl && emailPages++ < 20) {
    const parsed = new URL(emailUrl, "https://api.buttondown.com");
    if (parsed.protocol !== "https:" || parsed.hostname !== "api.buttondown.com") throw new Error("Unexpected Buttondown pagination URL");
    const page = await fetchJson(parsed.toString(), headers);
    draftCount = Number(page.count ?? draftCount + (page.results || []).length);
    for (const item of (page.results || [])) {
      if (drafts.length >= 10) break;
      drafts.push({ id: String(item.id || ""), slug: String(item.slug || ""), status: String(item.status || ""), send_enabled: env.NEWSLETTER_SEND_ENABLED === "true" && !!env.CONTENT_DRAFTS && /^opera-lirico-weekly-\d{4}-\d{2}-\d{2}-voiced$/.test(String(item.slug || "")) && item.status === "draft", subject: String(item.subject || "（无标题）").slice(0, 160), created: String(item.creation_date || "").slice(0, 10) });
    }
    emailUrl = page.next || null;
  }
  return {
    active_subscribers: active, new_subscribers_7d: new7, draft_count: draftCount, drafts,
    voice_breakdown: [...voiceCounts.entries()]
      .map(([voice, count]) => ({ voice, label: VOICE_LABELS[voice] || voice, count }))
      .sort((a, b) => b.count - a.count),
  };
}
async function getDashboardData(env) {
  const [cf, bd] = await Promise.allSettled([getCloudflare(env), getButtondown(env)]);
  return {
    generated_at: new Date().toISOString(),
    cloudflare: cf.status === "fulfilled" ? { ok: true, ...cf.value } : { ok: false, error: "读取失败，请检查 Cloudflare API Token、Account ID 和 Web Analytics 数据权限" },
    buttondown: bd.status === "fulfilled" ? { ok: true, ...bd.value } : { ok: false, error: "读取失败，请检查 Buttondown API Key" }
  };
}
const tipAttempts = new Map();
const tipLifetime = 30 * 86400;
const posterLifetime = 7 * 86400;
const inboxPath = "/api/social/inbox";
function postUrl(raw) {
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:" || url.port || url.username || url.password ||
        !/^(?:www\.|m\.|it-it\.)?(?:instagram|facebook)\.com$/.test(url.hostname) ||
        /^\/(?:login|accounts|sharer|dialog|l\.php)(?:[/.]|$)/i.test(url.pathname) ||
        !url.pathname.slice(1)) return "";
    const clean = new URL("https://" + url.hostname.replace(/^(www|m|it-it)\./, "") + url.pathname);
    if (clean.hostname === "facebook.com") {
      for (const key of ["story_fbid", "id", "v", "fbid"]) {
        const value = url.searchParams.get(key);
        if (value && /^[A-Za-z0-9_-]{1,120}$/.test(value)) clean.searchParams.set(key, value);
      }
    }
    return clean.href;
  } catch { return ""; }
}

async function submitTip(request, kv) {
  const origin = allowedOrigin(request);
  if (!PUBLIC_SITES.has(origin)) return json({error:"forbidden"},403);
  if (request.method === "OPTIONS") return new Response(null,{status:204,headers:corsHeaders(origin)});
  const reply = (status, error) => corsJson(error ? {error} : {ok:true}, status, origin);
  if (request.method !== "POST") return reply(405,"method_not_allowed");
  if (!kv) return reply(503,"unavailable");
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const now = Date.now();
  if (tipAttempts.size > 2000) {
    for (const [key, value] of tipAttempts) if (value.end <= now) tipAttempts.delete(key);
  }
  let attempts = tipAttempts.get(ip);
  if (!attempts || attempts.end <= now) {
    attempts = {count:0, end:now + 600000};
    if (tipAttempts.size >= 10000) return reply(429,"busy");
    tipAttempts.set(ip, attempts);
  }
  if (++attempts.count > 6) return reply(429,"rate_limited");
  if (!/^application\/json(?:;|$)/i.test(request.headers.get("Content-Type") || "")) return reply(415,"json_required");
  if (Number(request.headers.get("Content-Length")) > 600000) return reply(413,"too_large");
  let input;
  try {
    const reader = request.body.getReader(), decoder = new TextDecoder();
    let raw = "", size = 0;
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      if ((size += value.length) > 600000) { await reader.cancel(); return reply(413,"too_large"); }
      raw += decoder.decode(value,{stream:true});
    }
    input = JSON.parse(raw + decoder.decode());
  } catch { return reply(400,"invalid_json"); }
  if (input?.hp) return reply(202);
  if (input?.consent !== true) return reply(400,"consent_required");
  const caption = typeof input.text === "string" ? input.text.trim() : "";
  const poster = typeof input.poster === "string" ? input.poster : "";
  const url = input.url ? postUrl(input.url) : "";
  if (input.url && (!url || url.length > 1500)) return reply(400,"invalid_url");
  if (caption.length > 3000 || (!url && !poster && caption.length < 10)) return reply(400,"missing_text");
  if (poster && (poster.length > 550000 || poster.length % 4 || !poster.startsWith("/9j/") ||
      !/^[A-Za-z0-9+/]+={0,2}$/.test(poster))) return reply(400,"invalid_poster");
  // Include new evidence even if it is submitted against an existing post URL.
  const bytes = new TextEncoder().encode(JSON.stringify([url, caption, poster]));
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const id = Array.from(hash,b=>b.toString(16).padStart(2,"0")).join("");
  const record = {id, url, text:caption, has_poster:!!poster, created:new Date(now).toISOString()};
  try {
    if (!await kv.get("tip:"+id)) {
      if (poster) await kv.put("poster:"+id, poster, {expirationTtl:posterLifetime});
      await kv.put("tip:"+id, JSON.stringify(record), {expirationTtl:tipLifetime});
    }
    return reply(202);
  } catch { return reply(503,"unavailable"); }
}

async function privateInbox(request, env, url) {
  if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({error:"unauthorized"},401);
  const kv = env.CONTENT_DRAFTS;
  if (!kv) return json({error:"unavailable"},503);
  const id = url.pathname.slice(inboxPath.length+1);
  if (!id && request.method === "GET") {
    const cursor = url.searchParams.get("cursor");
    const page = await kv.list({prefix:"tip:",limit:30,...(cursor ? {cursor} : {})});
    const rows = await Promise.all(page.keys.map(k=>kv.get(k.name,"json")));
    const items = rows.filter(Boolean).sort((a,b)=>b.created.localeCompare(a.created));
    return json({items, next:page.list_complete ? null : page.cursor});
  }
  if (!/^[a-f0-9]{64}$/.test(id)) return json({error:"not_found"},404);
  const key = "tip:"+id;
  if (request.method === "GET") return json({poster:await kv.get("poster:"+id)});
  if (!sameOrigin(request)) return json({error:"forbidden"},403);
  if (request.method === "DELETE") {
    await Promise.all([kv.delete(key),kv.delete("poster:"+id)]);
    return json({ok:true});
  }
  if (request.method !== "PATCH") return json({error:"method_not_allowed"},405);
  const row = await kv.get(key,"json");
  if (!row) return json({error:"not_found"},404);
  const expiration = Math.floor(Date.parse(row.created)/1000)+tipLifetime;
  if (expiration < Date.now()/1000+90) return json({error:"expired"},410);
  const data = await request.json().catch(()=>null);
  if (!data?.analysis || JSON.stringify(data.analysis).length > 5000 ||
      data.analysis.publication_status !== "not_publishable") return json({error:"invalid_analysis"},400);
  row.analysis = data.analysis;
  row.checked = new Date().toISOString();
  if (typeof data.ocr === "string") {
    row.ocr = data.ocr.slice(0,4000);
    row.has_poster = false;
  }
  await kv.put(key, JSON.stringify(row), {expiration});
  if (typeof data.ocr === "string") await kv.delete("poster:"+id);
  return json({ok:true});
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/market" || url.pathname.startsWith("/api/market/")) {
      return market(request,env,{PUBLIC_SITES,corsJson,json,response,validSession,sameOrigin,getDashboardData,PAGE});
    }
    if (url.pathname === "/api/home" && request.method === "GET") return getHome(env.CONTENT_DRAFTS,json);
    if (url.pathname === "/home" || url.pathname === "/api/home-editor") {
      const signedIn = await validSession(request, env.OPS_DASHBOARD_PASSWORD);
      if (url.pathname === "/home" && request.method === "GET") {
        if (!signedIn) return response(PAGE);
        const page = response(editorHTML);
        const csp = page.headers.get("Content-Security-Policy");
        page.headers.set("Content-Security-Policy",csp.replace("img-src data:", "img-src data: blob: https://operalab.art/assets/"));
        return page;
      }
      if (!signedIn) return json({error:"请先登录后台"},401);
      if (url.pathname !== "/api/home-editor") return json({error:"请求方式不支持"},405);
      if (request.method !== "GET" && !sameOrigin(request)) return json({error:"请在后台页面内操作"},403);
      return editHome(request,env.CONTENT_DRAFTS,json);
    }
    if (url.pathname === "/api/social/tips") return submitTip(request,env.CONTENT_DRAFTS);
    if (url.pathname === inboxPath || url.pathname.startsWith(inboxPath+"/")) return privateInbox(request,env,url);
    if (url.pathname === "/api/admin/backup" && request.method === "GET") {
      const expected = env.OPS_BACKUP_TOKEN || "";
      const supplied = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
      if (!expected || expected.length < 32) return json({ error: "backup_not_configured" }, 503);
      if (!constantTimeEqual(supplied, expected)) return json({ error: "unauthorized" }, 401);
      if (!env.CONTENT_DRAFTS) return json({ error: "content_storage_not_configured" }, 503);
      try {
        const items = [];
        let totalBytes = 0;
        for (const prefix of ["draft:", "cover:"]) {
          let cursor;
          let pages = 0;
          do {
            const page = await env.CONTENT_DRAFTS.list({ prefix, limit: 1000, ...(cursor ? { cursor } : {}) });
            for (const key of page.keys) {
              const value = await env.CONTENT_DRAFTS.get(key.name);
              if (value === null) continue;
              totalBytes += new TextEncoder().encode(value).length;
              if (totalBytes > 15 * 1024 * 1024) return json({ error: "backup_size_limit_exceeded" }, 413);
              let parsed = value;
              try { parsed = JSON.parse(value); } catch {}
              items.push({ key: key.name, value: parsed, expiration: key.expiration || null, metadata: key.metadata || null });
              if (items.length > 2000) return json({ error: "backup_key_limit_exceeded" }, 413);
            }
            cursor = page.list_complete ? undefined : page.cursor;
            if (!page.list_complete && !cursor) throw new Error("KV pagination cursor missing");
            if (++pages > 10) throw new Error("KV pagination safety limit reached");
          } while (cursor);
        }
        return json({
          format: "opera-lirico-kv-backup-v1",
          exported_at: new Date().toISOString(),
          namespace: "opera-lirico-content-drafts",
          key_count: items.length,
          total_bytes: totalBytes,
          prefixes: ["draft:"],
          items
        }, 200, { "Content-Disposition": 'attachment; filename="opera-lirico-kv-backup.json"' });
      } catch (error) {
        return json({ error: "backup_export_failed", message: String(error?.message || "KV export failed").slice(0, 240) }, 500);
      }
    }
    if (url.pathname === "/api/subscribe") {
      const origin = allowedOrigin(request);
      if (origin === null) return json({ error: "origin_not_allowed" }, 403);
      if (request.method === "OPTIONS") {
        return new Response(null, { status: 204, headers: corsHeaders(origin) });
      }
      if (request.method !== "POST") return corsJson({ error: "method_not_allowed" }, 405, origin);
      if (!env.BUTTONDOWN_API_KEY) return corsJson({ error: "not_configured" }, 503, origin);
      const ip = request.headers.get("CF-Connecting-IP") || "unknown";
      const now = Date.now();
      const attempt = subscribeAttempts.get(ip) || { count: 0, start: now };
      if (now - attempt.start > 10 * 60 * 1000) { attempt.count = 0; attempt.start = now; }
      if (attempt.count >= 5) return corsJson({ error: "rate_limited" }, 429, origin);
      const raw = await request.text();
      if (raw.length > 2000) return corsJson({ error: "payload_too_large" }, 413, origin);
      let input = {};
      try { input = JSON.parse(raw); } catch { return corsJson({ error: "invalid_json" }, 400, origin); }
      // Honeypot: bots fill hidden fields. Pretend success, store nothing.
      if (typeof input.hp === "string" && input.hp.trim()) return corsJson({ ok: true, result: "pending_confirmation" }, 200, origin);
      const email = typeof input.email === "string" ? input.email.trim().toLowerCase().slice(0, 254) : "";
      const voice = typeof input.voice === "string" ? input.voice.trim() : "";
      if (!/^[^\s@]{1,64}@[^\s@]{1,180}\.[A-Za-z]{2,12}$/.test(email)) {
        return corsJson({ error: "invalid_email" }, 400, origin);
      }
      if (!VOICE_LABELS[voice] || voice === "unspecified") {
        return corsJson({ error: "invalid_voice" }, 400, origin);
      }
      if (input.consent !== true) return corsJson({ error: "consent_required" }, 400, origin);
      attempt.count++;
      subscribeAttempts.set(ip, attempt);
      let status;
      try {
        status = await createSubscriber(env, { email, voice, origin, ip: ip === "unknown" ? "" : ip });
      } catch (error) {
        return corsJson({ error: "upstream_unreachable" }, 502, origin);
      }
      if (status === 201) return corsJson({ ok: true, result: "pending_confirmation" }, 200, origin);
      // 400/409: address already on the list. Return the same answer as success so the
      // endpoint cannot be used to test whether a given address is subscribed.
      if (status === 400 || status === 409) return corsJson({ ok: true, result: "pending_confirmation" }, 200, origin);
      if (status === 429) return corsJson({ error: "upstream_rate_limited" }, 429, origin);
      return corsJson({ error: "upstream_error" }, 502, origin);
    }
    if (url.pathname === "/api/health" && request.method === "GET") return json({ ok: true, service: "opera-lirico-ops" });
    if (url.pathname === "/" && request.method === "GET") return response(PAGE);
    if (url.pathname === "/api/login" && request.method === "POST") {
      if (!env.OPS_DASHBOARD_PASSWORD || env.OPS_DASHBOARD_PASSWORD.length < 32) return json({ error: "login_not_configured" }, 503);
      if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
      const ip = request.headers.get("CF-Connecting-IP") || "unknown";
      const now = Date.now();
      const attempt = loginAttempts.get(ip) || { count: 0, start: now };
      if (now - attempt.start > 10 * 60 * 1000) { attempt.count = 0; attempt.start = now; }
      if (attempt.count >= 8) return json({ error: "rate_limited" }, 429);
      let input = {};
      try { input = await request.json(); } catch {}
      if (!constantTimeEqual(String(input.password || ""), env.OPS_DASHBOARD_PASSWORD || "")) {
        attempt.count++; loginAttempts.set(ip, attempt);
        return json({ error: "unauthorized" }, 401);
      }
      loginAttempts.delete(ip);
      const timestamp = String(Date.now());
      const signed = timestamp + "." + await signature(timestamp, env.OPS_DASHBOARD_PASSWORD);
      return json({ ok: true }, 200, { "Set-Cookie": cookie(signed, SESSION_TTL_SECONDS) });
    }
    if (url.pathname === "/api/session" && request.method === "GET") {
      return await validSession(request, env.OPS_DASHBOARD_PASSWORD) ? json({ ok: true }) : json({ error: "unauthorized" }, 401);
    }
    if (url.pathname === "/api/logout" && request.method === "POST") {
      if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
      return json({ ok: true }, 200, { "Set-Cookie": cookie("", 0) });
    }
    if (url.pathname === "/api/content/drafts" && request.method === "GET") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      if (!env.CONTENT_DRAFTS) return json({ error: "content_storage_not_configured" }, 503);
      const listed = await env.CONTENT_DRAFTS.list({ prefix: "draft:", limit: 50 });
      const items = await Promise.all(listed.keys.map(async key => {
        const value = await env.CONTENT_DRAFTS.get(key.name, "json");
        return value && typeof value === "object" ? value : null;
      }));
      return json({ items: items.filter(Boolean).sort((a,b) => String(b.created_at||"").localeCompare(String(a.created_at||""))) });
    }
    if (url.pathname === "/api/content/drafts" && request.method === "POST") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
      if (!env.CONTENT_DRAFTS) return json({ error: "content_storage_not_configured" }, 503);
      const raw = await request.text();
      if (raw.length > 1800000) return json({ error: "payload_too_large" }, 413);
      let item = {}; try { item = JSON.parse(raw); } catch { return json({ error: "invalid_json" }, 400); }
      const id = String(item.id || "");
      const source = String(item.source_url || "");
      const application = String(item.application_url || "");
      function validLink(raw){
        try {
          const value = new URL(raw);
          return raw.length <= 2000 && value.protocol==="https:" && !value.username && !value.password;
        } catch { return false; }
      }
      if (!/^[a-zA-Z0-9_-]{1,100}$/.test(id) || !String(item.title||"").trim() || !validLink(source) ||
          (application && !validLink(application)) || !/^[A-Za-z0-9+/]+=*$/.test(String(item.image_base64||"")) ||
          String(item.image_base64).length > 1400000) {
        return json({ error: "invalid_draft" }, 400);
      }
      const key = "draft:"+id;
      const existing = await env.CONTENT_DRAFTS.get(key, "json");
      // Correct only an unedited generated draft with the previous single-link template.
      // Compare the entire original caption before changing text or the rendered card.
      if (existing) {
        const marker = "- 官方链接："+source+"\n- 报名入口："+application;
        const caption = String(item.caption || "");
        // Before date-only cutoffs were supported, the generator omitted this
        // entire line. Match that exact format, never a different date or edit.
        const singleLink = caption.replace(marker,"- 官方链接："+application);
        const dateOnlyLegacy = singleLink.replace(/^- 申请截止：\d{4}-\d{2}-\d{2}（意大利当地时间）\n/m, "");
        // A later official recheck may have moved only the generated timestamp.
        const verifiedLine = /^- 最近核验：(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2}))$/m;
        const oldCheck = String(existing.caption || "").match(verifiedLine);
        const newCheck = singleLink.match(verifiedLine);
        const previous = oldCheck && newCheck && Date.parse(oldCheck[1]) < Date.parse(newCheck[1])
          ? existing.caption.replace(verifiedLine, newCheck[0]) : existing.caption;
        const migration = application && application!==source && !existing.application_url &&
          existing.source_url===application && existing.status==="pending_review" &&
          !existing.edited_at && existing.title===item.title && existing.category===item.category &&
          caption.includes(marker) && (previous===singleLink || previous===dateOnlyLegacy);
        if (!migration) return json({ ok: true, skipped: true, id, status: existing.status });
      }
      const record = {
        id, title: String(item.title).slice(0,240), category: String(item.category||"音乐机会").slice(0,80),
        caption: String(item.caption||"").slice(0,12000), source_url: source, application_url: application,
        image_base64: String(item.image_base64), status: "pending_review",
        created_at: existing?.created_at || new Date().toISOString(), updated_at: new Date().toISOString()
      };
      await env.CONTENT_DRAFTS.put(key, JSON.stringify(record), { expirationTtl: 60*60*24*30 });
      return json({ ok: true, id, status: record.status, refreshed: !!existing }, 201);
    }
    if (url.pathname.startsWith("/api/content/drafts/") && request.method === "PATCH") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
      if (!env.CONTENT_DRAFTS) return json({ error: "content_storage_not_configured" }, 503);
      const id = decodeURIComponent(url.pathname.slice("/api/content/drafts/".length));
      if (!/^[a-zA-Z0-9_-]{1,100}$/.test(id)) return json({ error: "invalid_id" }, 400);
      const record = await env.CONTENT_DRAFTS.get("draft:"+id, "json");
      if (!record) return json({ error: "not_found" }, 404);
      let input = {}; try { input = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
      if (input.review?.auto && (record.status!=="pending_review" ||
          (input.expected_updated_at && input.expected_updated_at!==record.updated_at))) {
        return json({ok:true, skipped:true, id, status:record.status});
      }
      if (input.status && !["pending_review","approved","needs_changes","published","archived"].includes(input.status)) return json({ error: "invalid_status" }, 400);
      if (input.caption !== undefined) record.caption = String(input.caption).slice(0,12000);
      if (input.status) record.status = input.status;
      if (input.review && typeof input.review === "object") {
        record.review = {
          reviewer: String(input.review.reviewer || "").slice(0, 40),
          auto: input.review.auto === true,
          decided_at: String(input.review.decided_at || "").slice(0, 40),
          reasons: Array.isArray(input.review.reasons)
            ? input.review.reasons.slice(0, 6).map((reason) => String(reason).slice(0, 200))
            : []
        };
      }
      record.updated_at = new Date().toISOString();
      await env.CONTENT_DRAFTS.put("draft:"+id, JSON.stringify(record), { expirationTtl: 60*60*24*30 });
      return json({ ok: true, id, status: record.status });
    }
    const newsletterPreviewMatch = url.pathname.match(/^\/api\/newsletter\/drafts\/(em_[A-Za-z0-9]+)$/);
    if (newsletterPreviewMatch && request.method === "GET") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      if (!env.BUTTONDOWN_API_KEY) return json({ error: "newsletter_not_configured" }, 503);
      try {
        const draft = await fetchJson("https://api.buttondown.com/v1/emails/" + newsletterPreviewMatch[1], { Authorization: "Token " + env.BUTTONDOWN_API_KEY });
        if (draft.status !== "draft" || !String(draft.slug || "").startsWith("opera-lirico-weekly-")) return json({ error: "draft_not_eligible" }, 409);
        return json({ id: draft.id, subject: String(draft.subject || "").slice(0, 2000), body: String(draft.body || "").slice(0, 180000), slug: draft.slug, status: draft.status });
      } catch (error) {
        return json({ error: "newsletter_preview_failed", message: String(error?.message || "Preview unavailable").slice(0, 200) }, 502);
      }
    }
    const newsletterSendMatch = url.pathname.match(/^\/api\/newsletter\/drafts\/(em_[A-Za-z0-9]+)\/send$/);
    if (newsletterSendMatch && request.method === "POST") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      const requestOrigin = request.headers.get("Origin");
      if (!requestOrigin || requestOrigin !== new URL(request.url).origin) return json({ error: "forbidden" }, 403);
      if (env.NEWSLETTER_SEND_ENABLED !== "true") return json({ error: "sending_disabled" }, 503);
      if (!env.BUTTONDOWN_API_KEY || !env.CONTENT_DRAFTS) return json({ error: "newsletter_send_storage_not_configured" }, 503);
      let input = {}; try { input = await request.json(); } catch {}
      if (input.confirm !== true) return json({ error: "explicit_confirmation_required" }, 400);
      const id = newsletterSendMatch[1];
      const lockKey = "newsletter-send:" + id;
      const previous = await env.CONTENT_DRAFTS.get(lockKey, "json");
      if (previous) return json({ error: "send_already_attempted", status: previous.status || "unknown", message: "该邮件已有发送尝试记录，请先核对 Buttondown 状态，不要重复点击。" }, 409);
      const lock = { status: "pending", started_at: new Date().toISOString(), email_id: id };
      await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify(lock), { expirationTtl: 60 * 60 * 24 * 30 });
      try {
        const headers = { Authorization: "Token " + env.BUTTONDOWN_API_KEY, "Content-Type": "application/json", "X-API-Version": "2026-04-01" };
        const current = await fetchJson("https://api.buttondown.com/v1/emails/" + id, { Authorization: headers.Authorization, "X-API-Version": headers["X-API-Version"] });
        const validSlug = /^opera-lirico-weekly-\d{4}-\d{2}-\d{2}-voiced$/.test(String(current.slug || ""));
        const maxRecipients = Number(env.NEWSLETTER_MAX_RECIPIENTS || 250);
        if (!Number.isInteger(maxRecipients) || maxRecipients < 1 || maxRecipients > 100000) {
          await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify({ ...lock, status: "blocked", reason: "invalid_recipient_limit", checked_at: new Date().toISOString() }), { expirationTtl: 60 * 60 * 24 * 30 });
          return json({ error: "recipient_limit_not_configured", message: "收件人数上限配置无效，已阻止发送。" }, 503);
        }
        const audience = await getButtondown(env);
        if (audience.active_subscribers > maxRecipients) {
          await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify({ ...lock, status: "blocked", reason: "recipient_limit_exceeded", recipients: audience.active_subscribers, max_recipients: maxRecipients, checked_at: new Date().toISOString() }), { expirationTtl: 60 * 60 * 24 * 30 });
          return json({ error: "recipient_limit_exceeded", message: "当前有效订阅人数超过发送上限，已阻止发送。" }, 409);
        }
        if (current.status !== "draft" || !validSlug || current.archival_mode !== "disabled") {
          await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify({ ...lock, status: "blocked", reason: "draft_validation_failed", checked_at: new Date().toISOString() }), { expirationTtl: 60 * 60 * 24 * 30 });
          return json({ error: "draft_validation_failed", message: "邮件状态、简报标识或归档设置不符合发送条件，已阻止发送。" }, 409);
        }
        const response = await fetch("https://api.buttondown.com/v1/emails/" + id, { method: "PATCH", headers, body: JSON.stringify({ status: "about_to_send" }), signal: AbortSignal.timeout(20000) });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
          await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify({ ...lock, status: "failed", provider_status: response.status, finished_at: new Date().toISOString() }), { expirationTtl: 60 * 60 * 24 * 30 });
          return json({ error: "buttondown_send_failed", message: String(result.detail || result.code || "Buttondown rejected the send request").slice(0, 200) }, 502);
        }
        await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify({ ...lock, status: "queued", finished_at: new Date().toISOString(), provider_status: response.status, recipients: audience.active_subscribers, max_recipients: maxRecipients }), { expirationTtl: 60 * 60 * 24 * 30 });
        return json({ ok: true, status: "已提交 Buttondown 发送队列", recipients: audience.active_subscribers, provider_status: response.status });
      } catch (error) {
        await env.CONTENT_DRAFTS.put(lockKey, JSON.stringify({ ...lock, status: "needs_manual_check", finished_at: new Date().toISOString() }), { expirationTtl: 60 * 60 * 24 * 30 });
        return json({ error: "send_result_uncertain", message: "发送结果暂时无法确认。已锁定重复操作，请先到 Buttondown 核对状态。" }, 502);
      }
    }
    if (url.pathname === "/api/workflows" && request.method === "GET") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      try {
        const source = await fetchJson("https://api.github.com/repos/OperaLirico/Opera-Lirico/actions/runs?per_page=30", {
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "Opera-Lirico-Operations-Dashboard"
        });
        const runs = (Array.isArray(source.workflow_runs) ? source.workflow_runs : []).filter(run => run.name !== "Workflow failure alert").slice(0, 20).map(run => ({
          id: run.id,
          name: String(run.name || "").slice(0, 160),
          event: String(run.event || ""),
          status: String(run.status || ""),
          conclusion: run.conclusion || null,
          branch: String(run.head_branch || "").slice(0, 120),
          created_at: run.created_at || null,
          html_url: run.html_url || ""
        }));
        return json({ updated_at: new Date().toISOString(), runs });
      } catch {
        return json({ error: "workflow_runs_unavailable" }, 502);
      }
    }
    if (url.pathname === "/api/discovery/coverage" && request.method === "GET") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      try {
        const coverage = await fetchJson("https://raw.githubusercontent.com/OperaLirico/Opera-Lirico/main/data/italy_discovery_coverage.json", {
          "User-Agent": "Opera-Lirico-Operations-Dashboard"
        });
        if (!coverage || !coverage.national_summary || !Array.isArray(coverage.regions)) {
          return json({ error: "coverage_report_invalid" }, 502);
        }
        return json(coverage);
      } catch {
        return json({ error: "coverage_report_unavailable" }, 502);
      }
    }
    if (url.pathname === "/api/data" && request.method === "GET") {
      if (!await validSession(request, env.OPS_DASHBOARD_PASSWORD)) return json({ error: "unauthorized" }, 401);
      if (!env.CF_ACCOUNT_ID || !env.CF_ANALYTICS_API_TOKEN || !env.CF_WEB_ANALYTICS_SITE_TAG || !env.BUTTONDOWN_API_KEY) return json({ error: "missing_configuration" }, 503);
      return json(await getDashboardData(env));
    }
    return json({ error: "not_found" }, 404);
  }
};
