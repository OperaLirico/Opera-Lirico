export const editorHTML=String.raw`<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex,nofollow"><title>编辑首页 · OperaLab</title>
<style>
*{box-sizing:border-box} [hidden]{display:none!important}
:root{--ink:#281e1b;--red:#77243a;--sub:#6b5b54;--line:#ded5c9;--paper:#faf8f3}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.6 system-ui,"PingFang SC",sans-serif}
button,input,select{font:inherit;color:inherit} button,select,.file{cursor:pointer}
a{color:inherit;text-underline-offset:4px}button,.file{display:inline-flex;align-items:center;justify-content:center;min-height:42px;padding:8px 15px;border:1px solid #cfc2b5;border-radius:4px;background:transparent;line-height:1.35;font-weight:500}
button:hover,.file:hover{background:#eee7dc}button:disabled{opacity:.42;cursor:default}
.primary,.primary:hover{color:white;border-color:var(--red);background:var(--red)}
:focus-visible{outline:2px solid #926130;outline-offset:3px}
header{border-bottom:1px solid var(--line);background:#fffdf9}
.wrap{width:min(1210px,93%);margin:auto}.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header .row{padding:16px 0}.brand{font:600 28px Georgia;letter-spacing:-1.6px}.brand i{font-style:normal;color:var(--red)}
.push,select.push{margin-left:auto!important}header a{font-size:14px}h1,h2,p{margin:0}h1{font:600 30px/1.4 Georgia,serif}h2,summary{font-size:17px;font-weight:650}
main{padding:28px 0 calc(38px + env(safe-area-inset-bottom))}
#note,small,.hint{color:var(--sub);font-size:13px}#note{margin:6px 0 22px;min-height:22px}
#note.error,#notice.error{color:#a72428}
.layout{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(330px,1fr);gap:clamp(18px,3vw,48px);align-items:start}
.visual{position:sticky;top:15px;min-width:0}.tabs{gap:0}.tabs button{padding:6px 14px;min-height:36px;font-size:14px}
.tabs button[aria-pressed=true]{color:var(--red);background:#f4e7e5;border-color:#ad7982}
#preview{container-type:inline-size;position:relative;isolation:isolate;overflow:hidden;background:#1f0a0d;color:#fff9ed;aspect-ratio:4.15;margin:15px auto 10px;min-height:min-content}
#preview img,#preview:before{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:-2}
#preview:before{content:"";z-index:-1;background:linear-gradient(90deg,#19080adc,transparent 71%)}
#preview.mobile{max-width:390px;aspect-ratio:390/257}
#preview.mobile:before{background:linear-gradient(0deg,#18070cf0,#14050940 55%,#14050917),linear-gradient(90deg,#170407bd,#17040794 56%,transparent 90%)}
.mock{padding:3cqw 7cqw;font-size:1.14cqw;line-height:1.55}.mock b{font:700 4cqw/1.3 Georgia,serif;letter-spacing:.022em;display:block;margin:.4cqw 0;overflow-wrap:anywhere}
.mock p{overflow-wrap:anywhere}.mobile .mock{padding:9cqw 4.6cqw;font-size:3.85cqw}.mobile .mock b{font-size:8.35cqw;margin:1.6cqw 0}
#demoDate{color:#f7e7d4;font-size:.95cqw}.mobile #demoDate{font-size:3.25cqw}
#demoInput{margin-top:1.5cqw;background:var(--paper);width:32cqw;border-radius:2px;padding:.9cqw 1cqw;color:#655453;display:flex;justify-content:space-between;gap:5px}
#demoInput span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mobile #demoInput{width:100%;margin-top:4cqw;padding:3.2cqw;font-size:4cqw}
#demoAd{position:absolute;bottom:3%;right:5%;background:#16070dd9;font-size:1.3cqw;padding:.5cqw 1cqw}
.mobile #demoAd{font-size:3.3cqw;top:1%;bottom:auto;padding:1cqw 2cqw}
.mobile:has(#demoAd:not([hidden])) .mock{padding-top:14cqw}
#view{display:none}
#slides{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:12px 0}
#slides button{min-width:0;display:block;padding:3px;text-align:left;border:2px solid transparent}
#slides img{width:100%;aspect-ratio:1.82;display:block;object-fit:cover;border-radius:2px}
#slides span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:6px 3px 4px;font-size:13px}
#slides [aria-pressed=true]{border-color:var(--red);color:var(--red);font-weight:650}
#slides .add{border:1px dashed #ac988a;text-align:center;color:var(--red);font-size:14px}
.rule{margin-top:24px;padding-top:18px;border-top:1px solid var(--line)}
.inputs{background:#fffefa;border:1px solid var(--line);border-radius:6px;min-width:0;padding:20px}
label{display:block;margin-top:12px;font-size:14px;color:#43362e;font-weight:550}
label small{font-weight:400}input,select{width:100%;min-width:0;background:#fffefa;border-radius:4px;border:1px solid #cfc2b5;font-size:16px;font-weight:400;padding:9px 10px;margin-top:5px}
input[type=range]{accent-color:var(--red);padding:0;height:30px}
input[type=checkbox]{width:17px;height:17px;vertical-align:-3px;accent-color:var(--red);margin-right:8px}
.actions{margin-top:12px}.compact button{font-size:14px;padding:7px 11px}.danger{color:#992733}
summary{cursor:pointer}#source{width:auto;max-width:100%;margin:0;font-size:14px}
dialog{border:none;border-radius:6px;width:min(92vw,660px);padding:22px;background:var(--paper);color:var(--ink)}
dialog::backdrop{background:#20151299}canvas{display:block;margin-top:14px;width:100%;height:auto;background:#201512}
footer{position:sticky;bottom:0;padding:12px 0 calc(12px + env(safe-area-inset-bottom));background:#fffefa;border-top:1px solid var(--line);z-index:2}
#notice{font-size:14px;flex:1;min-width:160px;color:#405d45}
@media(max-width:850px){.layout{grid-template-columns:1fr}.visual{position:static}main{padding-top:18px}h1{font-size:25px}#slides{gap:4px}
#view{display:inline-flex;margin-right:auto}footer button{font-size:14px;padding:8px 10px}
.inputs{padding:15px}.brand{font-size:23px}header .row{gap:14px}
footer .row{justify-content:flex-end;gap:7px}footer{padding-top:8px}
#notice{flex:1 0 100%;font-size:13px}.tabs button{padding:6px 10px}#source{max-width:160px}#note{margin-bottom:14px}
#preview:not(.mobile){aspect-ratio:3.3}.mock{font-size:1.7cqw}.mock b{font-size:5.2cqw}#demoDate{font-size:1.5cqw}
}
</style></head>
<body>
<header><div class="wrap row"><span class="brand">OperaLab<i>.</i></span>
<a class="push" href="/">运营后台</a><a href="https://operalab.art/" rel="noopener noreferrer" target="_blank">打开首页 ↗</a></div></header>
<main class="wrap">
<div class="row"><h1>编辑首页</h1><select class="push" id="source" aria-label="载入版本" disabled></select></div>
<p id="note" role="status">正在读取首页和草稿…</p>
<div id="editor" class="layout" hidden>
<section class="visual">
<div class="row"><h2>封面预览</h2><div class="row tabs push"><button id="wide">电脑</button><button id="narrow">手机</button></div></div>
<div id="preview"><img id="photo" alt=""><div class="mock">
<div id="demoDate">— 意大利时间</div><b id="demoTitle"></b><p id="demoSub"></p><div id="demoInput"><span id="demoHint"></span>→</div></div><div id="demoAd" hidden></div></div>
<p class="hint">预览仅供取景。日期和报名数量由网站自动更新。</p>
<div class="row rule"><h2>轮播顺序</h2><small id="counter" class="push"></small></div>
<div id="slides"></div>
<div class="row compact"><button id="left">← 前移</button><button id="right">后移 →</button><button class="push danger" id="remove">移除这张</button></div>
</section>
<section class="inputs">
<h2 id="editing">当前图片</h2>
<div class="row actions"><button id="upload">上传图片</button><button id="recrop">重新裁剪</button></div>
<small>JPG、PNG 或 WebP，最大 12 MB</small>
<input type="file" id="file" hidden accept="image/jpeg,image/png,image/webp">
<label>背景图片<select id="art"><option value="teatro.webp">剧院舞台</option><option value="piano.webp">晨光中的琴房</option><option value="arena.webp">露天歌剧之夜</option><option value="custom" disabled>已上传的图片</option></select></label>
<label>手机取景 <small>左右移动调整主体位置</small><input type="range" min="0" max="100" id="focus"></label>
<label>图片名称 <small>用于切换按钮或广告链接</small><input id="name" maxlength="12"></label>
<label>这张图的标题<input id="slideTitle" maxlength="14" placeholder="留空沿用首页标题"></label>
<label>这张图的副标题<input id="slideSub" maxlength="36" placeholder="留空沿用首页副标题"></label>
<label><input id="sponsor" type="checkbox">这是广告，显示「广告」标识和独立链接</label>
<div id="adFields" hidden><label>合作方网址<input id="url" type="url" placeholder="https://" maxlength="1000"></label>
<label>下架时间 <small id="zone"></small><input id="until" type="datetime-local"></label>
<p class="hint">到期后自动停止展示。请至少保留一张普通图片。</p></div>
<div class="rule"><h2>首页通用文案</h2>
<label>首页标题<input id="title" maxlength="14"></label>
<label>首页副标题<input id="subtitle" maxlength="36" placeholder="留空自动显示报名数量和大师班预告"></label>
<label>搜索框提示<input id="placeholder" maxlength="24"></label></div>
</section>
</div></main>
<footer hidden id="toolbar"><div class="wrap row"><span id="notice" role="status" aria-live="polite"></span><button id="view">看预览</button><button id="save">保存草稿</button><button class="primary" id="publish">发布到首页</button></div></footer>
<dialog id="crop" aria-labelledby="cropTitle"><h2 id="cropTitle">裁剪为横幅</h2><small>左侧留给标题，手机取景可在使用后调整。</small>
<canvas id="canvas" width="1920" height="640"></canvas>
<label>缩放<input id="zoom" type="range" min="100" max="300" value="100"></label>
<label>左右位置<input id="x" type="range" min="0" max="100"></label>
<label>上下位置<input id="y" type="range" min="0" max="100"></label>
<p id="cropError" role="alert"></p><div class="row actions"><button id="cancel" class="push">取消</button><button id="use" class="primary">使用这张图</button></div>
</dialog>
<script>
const $=id=>document.getElementById(id);
let versions, content, selected=0, dirty=false, busy=false, uploaded, mobile=innerWidth<850;
const current=()=>content.slides[selected];
const image=value=>value.startsWith('data:image/jpeg;base64,')?value:'https://operalab.art/assets/'+value;
const localTime=iso=>{
  if(!iso)return '';
  const date=new Date(iso);
  return new Date(+date-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
};
$('zone').textContent=Intl.DateTimeFormat().resolvedOptions().timeZone;
function message(value,error=false){$('notice').textContent=value;$('notice').classList.toggle('error',error)}
function changed(){dirty=true;message('有未保存的修改')}
function setView(small){
  mobile=small;
  $('preview').classList.toggle('mobile',small);
  $('wide').setAttribute('aria-pressed',String(!small));
  $('narrow').setAttribute('aria-pressed',String(small));
  preview();
}
function preview(){
  const s=current(), url=image(s.image);
  if($('photo').getAttribute('src')!==url)$('photo').src=url;
  $('photo').style.filter=url.startsWith('data:')?(mobile?'brightness(.57)':'brightness(.68)'):'';
  const offset=mobile?(s.image==='piano.webp'?-22:s.image==='arena.webp'?-17:0):0;
  $('photo').style.top=offset+'%';
  $('photo').style.maskImage=offset?'linear-gradient(black 80%,transparent)':'';
  $('photo').style.objectPosition=(mobile?s.focus:55)+'% center';
  $('demoTitle').textContent=s.title.trim()||content.title;
  $('demoSub').textContent=s.subtitle.trim()||content.subtitle.trim()||'试镜、比赛和大师班';
  $('demoHint').textContent=content.placeholder;
  $('demoAd').hidden=!s.ad;
  $('demoAd').textContent=s.ad?'广告　'+s.name+' ↗':'';
  const thumb=$('slides').children[selected];
  if(thumb)thumb.lastChild.textContent=(selected+1)+' · '+s.name;
}
function render(){
  const s=current(), count=content.slides.length;
  $('editing').textContent='第 '+(selected+1)+' 张图片';
  $('counter').textContent=count+' / 4 张';
  $('slides').replaceChildren();
  content.slides.forEach((v,i)=>{
    const b=document.createElement('button'),img=new Image(),label=document.createElement('span');
    img.src=image(v.image);img.alt='';label.textContent=(i+1)+' · '+v.name;
    b.setAttribute('aria-pressed',String(i===selected));b.append(img,label);
    b.onclick=()=>{selected=i;render();};$('slides').append(b);
  });
  if(count<4){
    const add=document.createElement('button');add.className='add';add.textContent='＋ 添加';
    add.onclick=()=>{content.slides.push({...versions.defaults.slides[0],name:'新图片'});selected=count;changed();render();};
    $('slides').append(add);
  }
  $('left').disabled=!selected;$('right').disabled=selected===count-1;$('remove').disabled=count===1;
  for(const field of ['title','subtitle','placeholder'])$(field).value=content[field];
  $('slideTitle').value=s.title;$('slideSub').value=s.subtitle;
  $('name').value=s.name;$('focus').value=s.focus;
  $('art').value=s.image.startsWith('data:')?'custom':s.image;
  $('sponsor').checked=!!s.ad;$('adFields').hidden=!s.ad;
  $('url').value=s.ad?.url||'';$('until').value=localTime(s.ad?.until);
  setView(mobile);
}
function options(value){
  $('source').replaceChildren();
  for(const [key,name] of Object.entries({live:'当前首页',draft:'上次草稿',previous:'上版首页',defaults:'最初的三张图'})){
    if(key!=='live'&&!versions[key])continue;
    $('source').add(new Option(name,key));
  }
  $('source').value=value;$('source').dataset.last=value;
  const stamp=versions.live?.savedAt;
  $('note').textContent=stamp?'上次发布于 '+new Date(stamp).toLocaleString('zh-CN'):'目前使用网站原有的图片和文案';
}
function load(key){
  selected=0;
  content=structuredClone(versions[key]?.content||versions.defaults);
  options(key);dirty=false;render();
  message(key==='live'?'修改后可先保存草稿。':'已载入所选版本，尚未发布。');
}
$('source').onchange=()=>{
  if(dirty&&!confirm('放弃未保存的修改，载入所选版本？')){$('source').value=$('source').dataset.last;return;}
  load($('source').value);
};
for(const id of ['title','subtitle','placeholder'])$(id).oninput=()=>{content[id]=$(id).value;changed();preview();};
for(const [id,key] of Object.entries({slideTitle:'title',slideSub:'subtitle',name:'name',focus:'focus'})){
  $(id).oninput=()=>{current()[key]=id==='focus'?Number($(id).value):$(id).value;changed();if(id==='focus')setView(true);else preview();};
}
$('art').onchange=()=>{
  const preset=versions.defaults.slides.find(v=>v.image===$('art').value);
  if(!preset)return;
  const s=current();s.image=preset.image;s.focus=preset.focus;
  if(!s.ad)s.name=preset.name;
  changed();render();
};
$('sponsor').onchange=()=>{
  if($('sponsor').checked)current().ad={url:'',until:''};else delete current().ad;
  changed();render();
};
$('url').oninput=()=>{current().ad.url=$('url').value;changed();};
$('until').oninput=()=>{
  current().ad.until=$('until').value?new Date($('until').value).toISOString().replace('.000Z','Z'):'';
  changed();
};
$('narrow').onclick=()=>setView(true);$('wide').onclick=()=>setView(false);
$('view').onclick=()=>document.querySelector('.visual').scrollIntoView({block:'start'});
function move(dir){const list=content.slides;list.splice(selected+dir,0,list.splice(selected,1)[0]);selected+=dir;changed();render();}
$('left').onclick=()=>move(-1);$('right').onclick=()=>move(1);
$('remove').onclick=()=>{
  if(!confirm('从轮播中移除这张图和它的专属文案？'))return;
  content.slides.splice(selected,1);selected=Math.min(selected,content.slides.length-1);changed();render();
};
function crop(){
  const canvas=$('canvas'),ctx=canvas.getContext('2d',{alpha:false});
  const w=uploaded.naturalWidth,h=uploaded.naturalHeight;
  const scale=Math.max(canvas.width/w,canvas.height/h)*Number($('zoom').value)/100;
  const width=w*scale,height=h*scale;
  ctx.fillStyle='#21100e';ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(uploaded,(canvas.width-width)*$('x').value/100,(canvas.height-height)*$('y').value/100,width,height);
}
$('upload').onclick=()=>$('file').click();
$('recrop').onclick=()=>openCrop(image(current().image));
$('file').onchange=async()=>{
  const file=$('file').files[0];$('file').value='';
  if(!file)return;
  if(!['image/jpeg','image/webp','image/png'].includes(file.type)||file.size>12*1024*1024)return message('请选择 12 MB 以内的 JPG、PNG 或 WebP 图片',true);
  const objectURL=URL.createObjectURL(file);
  try{await openCrop(objectURL);}finally{URL.revokeObjectURL(objectURL);}
};
async function openCrop(src){
  $('editor').inert=true;$('source').disabled=$('publish').disabled=$('save').disabled=true;
  try{
    uploaded=new Image();
    if(src.startsWith('https:'))uploaded.crossOrigin='anonymous';
    uploaded.src=src;await uploaded.decode();
    if(uploaded.naturalWidth*uploaded.naturalHeight>50000000)throw Error();
    $('x').value=50;$('y').value=50;$('zoom').value=100;
    $('cropError').textContent='';crop();$('crop').showModal();
  }catch{message('无法打开图片，请换一张尺寸较小的图片。',true);}
  finally{$('editor').inert=false;$('source').disabled=$('publish').disabled=$('save').disabled=false;}
}
for(const id of ['x','y','zoom'])$(id).oninput=crop;
$('crop').onclose=()=>{uploaded=null;};
$('cancel').onclick=()=>$('crop').close();
$('use').onclick=()=>{
  const canvas=$('canvas');
  for(const q of [.88,.76,.62,.48,.36,.25]){
    const data=canvas.toDataURL('image/jpeg',q);
    if(data.length<=375000 && data.startsWith('data:image/jpeg;base64,')){
      current().image=data;current().focus=70;$('crop').close();changed();render();return;
    }
  }
  $('cropError').textContent='图片过大，请缩小后再试';
};
async function request(payload){
  const res=await fetch('/api/home-editor',payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{cache:'no-store'});
  if(res.status===401)throw Error('登录已过期，请在新标签页登录后台后重试。');
  const data=await res.json();
  if(!res.ok)throw Error(data.error||'请稍后重试');
  return data;
}
async function save(publish){
  if(busy||publish&&!confirm('确定发布到 OperaLab 首页？所有访客都能看到这些图片和文字。'))return;
  const key=publish?'live':'draft';
  busy=true;$('editor').inert=true;$('source').disabled=$('publish').disabled=$('save').disabled=true;
  message(publish?'正在发布…':'正在保存…');
  try{
    const result=await request({action:publish?'publish':'draft',revision:versions[key]?.revision??null,content});
    if(publish)versions.previous=versions.live;
    versions[key]={...result,content:structuredClone(content)};
    dirty=false;options(key);
    message(publish?'已发布。刷新首页查看，全球同步可能需要一两分钟。':'草稿已保存，访客看到的首页没有变化。');
  }catch(err){message(err.message,true);}
  finally{busy=false;$('editor').inert=false;$('source').disabled=$('publish').disabled=$('save').disabled=false;}
}
$('save').onclick=()=>save(false);$('publish').onclick=()=>save(true);
addEventListener('beforeunload',event=>{if(dirty||busy){event.preventDefault();event.returnValue=true;}});
request().then(v=>{
  versions=v;$('source').disabled=false;$('editor').hidden=$('toolbar').hidden=false;
  load(v.draft&&(!v.live||v.draft.savedAt>v.live.savedAt)?'draft':'live');
}).catch(err=>{$('note').textContent=err.message;$('note').classList.add('error');});
</script></body></html>`;
