// Load the original image only on request. No contact data or third-party requests.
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
    <figure><img alt="OperaLab 客服微信二维码" width="888" height="1131">
    <figcaption>微信扫码添加客服</figcaption></figure>
    <p class="ol-hint" aria-live="polite">手机端可保存二维码后，在微信中识别。</p>
    <div class="ol-actions"><a download="OperaLab-微信客服.jpg">保存二维码</a><button type="button">关闭</button></div>
  </div>`;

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
  button.addEventListener('click', () => {
    if (restore) return;
    if (!dialog.isConnected) document.body.append(dialog);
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
      button.focus({preventScroll:true});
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
    if (e.target===dialog || e.target.closest('button')) dismiss();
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
