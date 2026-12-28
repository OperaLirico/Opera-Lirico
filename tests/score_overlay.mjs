import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';

// Optional, offline comparison. Never load a third-party script on the actual site.
const [dist,base='http://127.0.0.1:4173']=process.argv.slice(2);
assert(dist && /^http:\/\/127\.0\.0\.1:\d+$/.test(base),'Provide unpacked dist/ and a loopback test server');
function checked(file,sha) {
  const b=fs.readFileSync(file);
  assert.equal(createHash('sha256').update(b).digest('hex'),sha,file);
  return b;
}
const css=checked(path.join(dist,'annotorious.css'),'39c60e5ca2304bd0ba4ef3274fdda5ca6fb228877c32f5f279462d968b439281');
const js=checked(path.join(dist,'annotorious.js'),'4713f7d614ff39c8d0ac1694b9b3c7a1ad44fe04c9a356c35fe399a2648ee7f0');
const book=JSON.parse(fs.readFileSync('data/study/index.json')).editions.find(e=>e.id==="loc-2023821331-millard");
const scan=checked(book.pages[0].image,book.pages[0].sha256);
const at=book.handout.flatMap(h=>h.at).filter(a=>a[0]===1);
assert.equal(at.length,6);
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true});
try {
  for(const width of [320,390,1280]){
    const context=await browser.newContext({viewport:{width,height:width===320?640:850},locale:'zh-CN',serviceWorkers:'block'});
    const page=await context.newPage();
    page.setDefaultTimeout(7500);
    await page.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
    await page.goto(base+'/#music-library/'+book.id+'/1/'+book.sha256);
    await page.locator('.study-sheet img').waitFor();
    await page.evaluate(()=>document.fonts.ready);
    assert.equal(await page.locator('.study-sheet img').evaluate(async el=>{
      const bytes=await (await fetch(el.src)).arrayBuffer();
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
        b=>b.toString(16).padStart(2,'0')).join('');
    }),book.pages[0].sha256);
    const markers=page.locator('.study-notes .study-locations button');
    assert.equal(await markers.count(),6);
    const errors=[];
    for(const [i,[,x,y]] of at.entries()){
      await markers.nth(i).click();
      await page.waitForTimeout(100);
      errors.push(await page.locator('.study-frame i').evaluate((m,[x,y])=>{
        const f=m.parentElement.getBoundingClientRect(),img=m.parentElement.querySelector('img').getBoundingClientRect();
        const l=getComputedStyle(m,'::before'),t=getComputedStyle(m,'::after');
        const row=parseFloat(l.top)+parseFloat(l.borderTopWidth);
        const col=parseFloat(t.left)+parseFloat(t.borderLeftWidth);
        return (m.hidden||getComputedStyle(m).visibility!=='visible'||col<9||row<9||col>f.width-9||row>f.height-9)?null:
        Math.max(Math.abs(f.left+col-img.left-img.width*x/1000),Math.abs(f.top+row-img.top-img.height*y/1000));
      },[x,y]));
    }
    const w=await page.locator('.study-sheet img').evaluate(el=>el.getBoundingClientRect().width);
    assert.equal(await page.locator('.study-sheet img').evaluate(el=>el.naturalWidth),1415);
    await page.locator('[aria-label="下一页"]').click();
    await page.locator('.study-notes h3').filter({hasText:'spuntò'}).waitFor();
    await page.locator(".study-locations button").first().click();
    const flow=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1&&document.querySelector('.study-reader').scrollWidth<=innerWidth+1);
    await context.close();

    const off=await browser.newContext({viewport:{width,height:850},serviceWorkers:'block',offline:true});
    const p=await off.newPage();
    p.setDefaultTimeout(5000);
    await p.route('**/*',r=>r.abort());
    p.on('pageerror',err=>console.error('overlay',err.message));
    const bytes=scan.toString('base64');
    await p.setContent('<style>body{margin:0}img{width:'+w+'px;height:auto;display:block}</style><img id="score" src="data:image/png;base64,'+bytes+'">');
    await p.addStyleTag({content:css.toString()});
    await p.addScriptTag({content:js.toString()});
    await p.evaluate(async at=>{
      const img=document.getElementById('score');
      await img.decode();
      const an=Annotorious.createImageAnnotator(img,{drawingEnabled:false,theme:'light'});
      an.setAnnotations(at.map(([,u,v],i)=>{
        const id='n'+i,x=img.naturalWidth*u/1000-16,y=img.naturalHeight*v/1000-12;
        return {id,bodies:[],target:{annotation:id,selector:{type:'RECTANGLE',geometry:{x,y,w:32,h:24,bounds:{minX:x,minY:y,maxX:x+32,maxY:y+24}}}}};
      }));
    },at);
    await p.waitForFunction(()=>document.querySelectorAll('.a9s-annotation .a9s-inner').length===6);
    await p.waitForTimeout(100);
    const ann=await p.evaluate(at=>{
      const r=document.querySelector('img').getBoundingClientRect();
      return at.map(([,u,v],i)=>{
        const el=document.querySelector('[data-id=n'+i+'] .a9s-inner');
        const mark=el.getBoundingClientRect();
        if(mark.width<=0||mark.height<=0)throw Error("zero area");
        return Math.max(Math.abs(mark.x+mark.width/2-r.x-u*r.width/1000),Math.abs(mark.y+mark.height/2-r.y-v*r.height/1000));
      });
    },at);
    const within = xs=>xs.filter(x=>Number.isFinite(x) && x<2).length;
    console.log(JSON.stringify({width,renderWidth:w,noOverflow:flow,edgeHits:within(errors),
      overlayHits:within(ann),edgeErrors:errors,overlayErrors:ann}));
    assert(flow);
    assert.equal(within(errors),at.length);
    assert.equal(within(ann),at.length);
    await off.close();
  }

}finally{await browser.close()}
