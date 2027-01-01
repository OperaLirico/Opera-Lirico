// Load the original image only on request. Feedback and opt-in counters are independent.
(() => {
  const footer = document.querySelector('footer');
  if (!footer || document.getElementById('ol-contact')) return;
  const root = new URL('.', document.currentScript.src);
  const imageURL = new URL('wechat-contact.jpg', root).href;
  const button = document.createElement('button');
  button.type = 'button';
  button.id = 'ol-contact';
  button.setAttribute('aria-haspopup','dialog');
  button.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 11a9 8 0 0 1-9 8c-1.6 0-3-.3-4.3-.9L3 20l1.5-4.6A7.4 7.4 0 0 1 3 11a9 8 0 0 1 18 0Z"/><path d="M8 11h.2m3.7 0h.2m3.7 0h.2"/></svg>客服与反馈`;
  (footer.querySelector('nav') || footer).append(button);

  const dialog = document.createElement('dialog');
  dialog.id = 'ol-feedback';
  dialog.setAttribute('aria-labelledby','ol-feedback-title');
  dialog.setAttribute('aria-describedby','ol-feedback-body');
  dialog.setAttribute('aria-modal','true');
  dialog.setAttribute('role','dialog');
  dialog.setAttribute('data-nosnippet','');
  dialog.innerHTML = `<div class="ol-card">
    <button class="ol-x" type="button" aria-label="关闭客服与反馈" autofocus>
      <svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="m5 5 14 14M5 19 19 5"/></svg>
    </button>
    <h2 id="ol-feedback-title">客服与反馈</h2>
    <p id="ol-feedback-body">感谢你使用 OperaLab！<br>如果你在使用过程中遇到问题，或有任何功能建议、信息纠错及合作意向，欢迎通过微信联系我们。</p>
    <details class="ol-input"><summary>提交反馈或补充信息</summary>
      <form>
        <label>反馈类型<select name="kind"><option>专业需求</option><option>信息遗漏</option><option>信息错误</option><option>功能建议</option><option>使用体验</option><option>成功案例</option></select></label>
        <label>相关专业<select name="subject"><option value="all">不限专业</option><option value="vocal">声乐</option><option value="opera_coaching">艺术指导</option><option value="collaborative_piano">合作钢琴</option><option value="piano">钢琴</option></select></label>
        <label>遇到了什么问题？<textarea name="problem" maxlength="360" rows="3" required placeholder="例如，哪所学校、哪个项目、哪条日期需要核对？"></textarea></label>
        <p>请勿填写姓名、联系方式、链接或私聊内容。仅供团队改进服务，30 天后删除，不会公开。</p>
        <label><input type="checkbox" name="consent" required> 同意提交上述反馈</label>
        <button type="submit">提交反馈</button><p role="status"></p>
      </form>
    </details>
    <details class="ol-input"><summary>可选的使用统计</summary>
      <p>同意后，本机记录首次使用日期和当天已计项目，向 Cloudflare 发送页面类别、专业筛选、搜索有无结果、加入清单、报名点击、看谱、简报提交和回访事件。每类每天最多一次，不含身份标识、清单内容或搜索词。事件保留 45 天，可随时取消并清除本机记录。</p>
      <label><input type="checkbox" id="ol-measure"> 允许使用统计</label><p role="status"></p>
    </details>
    <figure><img alt="OperaLab 客服微信二维码" width="888" height="1131">
    <figcaption>微信扫码添加客服</figcaption></figure>
    <p class="ol-hint" aria-live="polite">手机端可保存二维码后，在微信中识别。</p>
    <div class="ol-actions"><a download="OperaLab-微信客服.jpg">保存二维码</a><button type="button">关闭</button></div>
  </div>`;

  const post = (route,data) => fetch('https://opera-lirico-ops.wl19971007.workers.dev/api/market/'+route,{
    method:'POST',headers:{'Content-Type':'application/json'},credentials:'omit',referrerPolicy:'no-referrer',
    body:JSON.stringify({...data,consent:true}),keepalive:true,signal:AbortSignal.timeout(12000)
  });
  const form=dialog.querySelector('form');
  form.addEventListener('submit',async e=>{
    e.preventDefault();
    const status=form.querySelector('[role=status]'), submit=form.querySelector('button');
    if(submit.disabled)return;
    const {subject,kind,problem}=Object.fromEntries(new FormData(form));
    submit.disabled=true;
    status.textContent='提交中…';
    try{
      const response=await post('feedback',{subject,kind,problem});
      if(response.status===400){status.textContent='请检查问题描述，去掉个人信息、链接和连续长数字。';return;}
      if(!response.ok)throw Error();
      form.reset();
      status.textContent='已收到，谢谢你的反馈。';
    }catch{status.textContent='暂未确认收到，请稍后再试或通过下方微信联系。';}
    finally{submit.disabled=false;}
  });
  const opt=dialog.querySelector('#ol-measure'), storage='operalab.voluntary.v1';
  const notice=opt.parentElement.nextElementSibling;
  const blocked=navigator.globalPrivacyControl||navigator.doNotTrack==='1';
  function measure(event,extended=false){
    if(blocked)return;
    try{
      const state=JSON.parse(localStorage.getItem(storage));
      if(!state||!Number.isInteger(state.first)||(extended&&!state.actions))return;
      const today=Math.floor(Date.now()/86400000);
      if(state.day!==today){state.day=today;state.flags=[];}
      const age=today-state.first;
      const keys=[event,age===0?'new':'return'];
      const week=Math.floor((today+3)/7);
      if(week!==state.week){state.week=week;keys.push('distinct');}
      if(age===7||age===30)keys.push('d'+age);
      const send=keys.filter(k=>!state.flags.includes(k));
      if(!send.length)return;
      state.flags.push(...send);
      localStorage.setItem(storage,JSON.stringify(state));
      for(const event of send)post('event',{event}).catch(()=>{});
    }catch{}
  }
  const pages={'open-calls':'calls',conservatori:'schools','opera-academies':'training','music-library':'music'};
  function pageView(){
    const area=location.pathname.slice(new URL('../',root).pathname.length).split('/')[0];
    const section=Object.hasOwn(pages,location.hash.slice(1))?pages[location.hash.slice(1)]:null;
    const name=section||({calls:'calls',schools:'schools',courses:'courses',academies:'training',music:'music',
      'voice-anatomy.html':'voice','masterclasses.html':'courses','index.html':'home','':'home'})[area]||'other';
    measure('page_'+name);
  }
  function disable(){
    opt.disabled=true;opt.checked=false;
    notice.textContent='浏览器隐私设置已关闭可选统计。';
  }
  try{
    if(blocked){localStorage.removeItem(storage);disable();}
    else opt.checked=!!localStorage.getItem(storage);
  }catch{disable();}
  opt.addEventListener('change',()=>{
    try{
      if(!opt.checked){localStorage.removeItem(storage);return;}
      localStorage.setItem(storage,JSON.stringify({first:Math.floor(Date.now()/86400000),actions:true}));
      pageView();
    }catch{disable();}
  });
  pageView();
  window.addEventListener('hashchange',pageView);
  document.addEventListener('click',e=>{
    if(!e.target.closest)return;
    const filter=e.target.closest('[data-subject]'), section=e.target.closest('[data-open]')?.dataset.open;
    if(filter)measure('filter_'+(filter.dataset.subject||'all'));
    if(Object.hasOwn(pages,section))measure('page_'+pages[section]);
    const link=e.target.closest('a[href]');
    if(!link)return;
    if(link.origin!==location.origin&&/申请入口|报名页面|报名入口|查看报名方式|方向报名/.test(link.textContent))measure('apply');
    if(/乐谱|看谱|查看谱面|打开谱面/.test(link.textContent)||/\/music\/[^/]+\/|\/study\//.test(link.pathname))measure('score');
  },true);
  document.addEventListener('submit',e=>{if(e.target.id==='newsletterForm')measure('subscribe');},true);
  document.addEventListener('operalab-pending',()=>measure('pending'));
  // Only new consent after these categories were disclosed covers these events.
  for(const key of ['search-hit','search-empty','saved']){
    document.addEventListener('operalab-'+key,()=>measure(key,true));
  }

  const img = dialog.querySelector('img'), save = dialog.querySelector('a');
  const hint = dialog.querySelector('.ol-hint'), close = dialog.querySelector('.ol-x');
  const native = typeof dialog.showModal === 'function';
  const needHold = !('download' in save) || /MicroMessenger/i.test(navigator.userAgent);
  save.href = imageURL;
  save.addEventListener('click', e => {
    if (needHold) e.preventDefault();
    hint.textContent = needHold ? '请长按上方二维码，选择“保存图片”或“识别图中二维码”。' : '未自动下载时，可长按二维码保存图片，或在电脑上右键另存为。';
  });
  img.addEventListener('error', () => {
    hint.textContent = '图片暂时无法载入，请检查网络后重新打开。';
    save.hidden = true;
  });
  img.addEventListener('load', () => { save.hidden = false; });
  let restore, timer;
  function finish() {
    if (!restore) return;
    clearTimeout(timer);
    dialog.classList.remove('ol-leaving');
    if (native && dialog.open) dialog.close();
    else dialog.removeAttribute('open');
    restore();
    restore = null;
  }
  function dismiss() {
    if (!restore || dialog.classList.contains('ol-leaving')) return;
    dialog.classList.add('ol-leaving');
    timer = setTimeout(finish, matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 140);
  }
  document.addEventListener('click', e => {
    const trigger=e.target.closest?.('#ol-contact,[data-feedback]');
    if(!trigger)return;
    if (restore) return;
    if (!dialog.isConnected) document.body.append(dialog);
    if(trigger.dataset.feedback){
      form.closest('details').open=true;
      if(!form.elements.problem.value.trim()){
        form.reset();
        form.elements.kind.value=trigger.dataset.feedback;
        form.elements.subject.value=document.querySelector('[data-subject][aria-pressed=true]')?.dataset.subject||'all';
        form.elements.problem.placeholder=trigger.dataset.feedback==='专业需求'?
          '希望收到哪个专业、哪类机会的提醒？这是需求反馈，不会订阅邮件。':'请填写遗漏的院校或项目名称。不会附带搜索词。';
        form.querySelector('[role=status]').textContent='';
      }
    }
    const {scrollX:x,scrollY:y}=window;
    const body=document.body, html=document.documentElement;
    const previous=body.getAttribute('style'), overflow=html.style.overflow;
    const background=[...body.children].filter(el=>el!==dialog && !el.hasAttribute('inert'));
    if (!native) background.forEach(el=>el.setAttribute('inert',''));
    restore=()=>{
      if (!native) background.forEach(el=>el.removeAttribute('inert'));
      if (previous===null) body.removeAttribute('style');
      else body.setAttribute('style', previous);
      html.style.overflow=overflow;
      (trigger.isConnected?trigger:button).focus({preventScroll:true});
      window.scrollTo({left:x,top:y,behavior:'instant'});
    };
    Object.assign(body.style,{position:'fixed',top:-y+'px',left:-x+'px',width:body.clientWidth+'px'});
    html.style.overflow='hidden';
    hint.textContent='手机端可保存二维码后，在微信中识别。';
    if (!img.src || !img.naturalWidth) img.src=imageURL;
    if (native) dialog.showModal();
    else dialog.setAttribute('open','');
    dialog.scrollTop=0;
    close.focus({preventScroll:true});
  });
  dialog.addEventListener('cancel',e=>{ e.preventDefault(); dismiss(); });
  dialog.addEventListener('click',e=>{
    if (e.target===dialog || e.target.closest('.ol-x,.ol-actions button')) dismiss();
  });
  dialog.addEventListener('keydown',e=>{
    if (e.key==='Escape') { e.preventDefault(); e.stopPropagation(); dismiss(); }
    const last=dialog.querySelector('.ol-actions button');
    if(e.key==='Tab' && ((e.shiftKey && e.target===close) || (!e.shiftKey && e.target===last))) {
      e.preventDefault();
      (e.shiftKey?last:close).focus();
    }
  });
  window.addEventListener('pagehide',finish);
})();
