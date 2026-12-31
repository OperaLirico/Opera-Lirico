/* Keep the static cover usable even when the editor or network is unavailable. */
(() => {
  const program = [
    {file:'piano.webp', name:'晨光中的琴房'},
    {file:'arena.webp', name:'露天歌剧之夜'}
  ];
  const cover = document.querySelector('#top.opening');
  if (!cover) return;
  const tools = cover.querySelector('.stage-tools');
  const controls = tools.querySelector('.stage-switch');
  const toggle = controls.querySelector('.stage-toggle');
  const partner = tools.querySelector('.stage-partner');
  const heading = cover.querySelector('h1'), summary = cover.querySelector('#issueSummary');
  const original = cover.querySelector('img.stage');
  const fallbackSummary = summary.textContent;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const scenes = [];
  let active, timer, touch, hovering = false, inView = true;
  let paused = motion.matches || !!navigator.connection?.saveData;

  function schedule() {
    clearTimeout(timer);
    toggle.classList.toggle('paused', paused);
    toggle.setAttribute('aria-label', paused ? '播放轮播' : '暂停轮播');
    if (paused || hovering || !inView || document.hidden || tools.hidden ||
        cover.querySelector('form:focus-within') || document.activeElement === partner) return;
    timer = setTimeout(() => step(1), 7000);
  }

  function show(scene) {
    active = scene;
    if (scene?.copy) {
      heading.textContent = scene.copy.title;
      summary.dataset.caption = scene.copy.subtitle;
      summary.textContent = scene.copy.subtitle || summary.dataset.automatic || fallbackSummary;
    }
    for (const item of scenes) {
      item.img.classList.toggle('is-current', item === scene);
      item.button.setAttribute('aria-pressed', String(item === scene));
    }
    partner.hidden = !scene?.href;
    partner.querySelector('strong').textContent = scene?.href ? scene.name : '';
    if (scene?.href) partner.href = scene.href;
    else partner.removeAttribute('href');
    schedule();
  }

  function step(direction) {
    const ready = scenes.filter(item => item.ready);
    if (ready.length > 1) show(ready[(ready.indexOf(active) + direction + ready.length) % ready.length]);
  }

  function refresh() {
    const ready = scenes.filter(item => item.ready);
    tools.hidden = ready.length < 2 && !ready[0]?.href;
    controls.hidden = ready.length < 2;
    cover.classList.toggle('has-stages', !tools.hidden);
    cover.classList.toggle('has-partner', ready.some(item => item.href));
    if (!active?.ready) show(ready[0]);
    else schedule();
  }

  function add(img, name, href, copy) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'stage-pick';
    button.setAttribute('aria-label', '切换到' + (href ? '广告 · ' : '') + name);
    button.hidden = true;
    controls.append(button);
    // Keep the original cover first even if another file loads faster.
    const item = {img, button, name, href, copy, ready:scenes.length === 0};
    scenes.push(item);
    button.addEventListener('click', () => { paused = true; show(item); });
    const loaded = async () => {
      if (img.naturalWidth && img.decode) await img.decode().catch(() => {});
      item.ready = img.naturalWidth > 0;
      button.hidden = !item.ready;
      refresh();
    };
    if (img.complete) loaded();
    else {
      img.addEventListener('load', loaded, {once:true});
      img.addEventListener('error', loaded, {once:true});
    }
    return item;
  }

  // A promotion must be labelled, time-limited, and link directly to an HTTPS page.
  function placement(ad) {
    try {
      const url = new URL(ad.url);
      if (url.protocol !== 'https:' || url.username || url.password ||
          !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(ad.until) ||
          !(Date.parse(ad.until) > Date.now())) return;
      return url.href;
    } catch { return; }
  }

  function expire(item, until) {
    const remaining = until - Date.now();
    if (remaining > 0) {
      setTimeout(() => expire(item, until), Math.min(remaining, 86400000));
      return;
    }
    scenes.splice(scenes.indexOf(item), 1);
    item.img.remove();
    item.button.remove();
    if (active === item) active = null;
    refresh();
  }

  function startDefault() {
    add(original, '剧院舞台');
    for (const scene of program) {
      if (!/^[a-z0-9-]+\.webp$/.test(scene.file) || !scene.name?.trim() || [...scene.name].length > 12) continue;
      const href = scene.ad && placement(scene.ad);
      if ('ad' in scene && !href) continue;
      const img = new Image();
      img.className = 'stage';
      img.alt = '';
      img.decoding = 'async';
      img.fetchPriority = 'low';
      img.src = 'assets/' + scene.file;
      cover.insertBefore(img, cover.querySelector('.cover'));
      const item = add(img, scene.name, href);
      if (href) expire(item, Date.parse(scene.ad.until));
    }
  }

  async function publishedCover() {
    if (!['operalab.art','www.operalab.art','operalirico.github.io'].includes(location.hostname)) return;
    const response = await fetch('https://opera-lirico-ops.wl19971007.workers.dev/api/home', {
      credentials:'omit', referrerPolicy:'no-referrer', signal:AbortSignal.timeout(6000)
    });
    if (!response.ok) return;
    const data = await response.json();
    const plain = (value,n) => typeof value === 'string' && [...value].length <= n;
    if (!data || !plain(data.title,14) || !data.title || !plain(data.subtitle,36) ||
        !plain(data.placeholder,24) || !data.placeholder || !Array.isArray(data.slides) ||
        !data.slides.length || data.slides.length > 4) return;
    // Decode before replacing the static cover. A broken image cannot blank the page.
    const prepared = await Promise.all(data.slides.map(async s => {
      if (!plain(s?.name,12) || !s.name || !plain(s.title,14) || !plain(s.subtitle,36) ||
          !Number.isInteger(s.focus) || s.focus<0 || s.focus>100) return;
      const local = ['teatro.webp','piano.webp','arena.webp'].includes(s.image);
      if (!local && (typeof s.image!=='string' || s.image.length>375000 ||
          !s.image.startsWith('data:image/jpeg;base64,'))) return;
      const href = s.ad && placement(s.ad);
      if ('ad' in s && !href) return;
      const img = new Image();
      img.className='stage';
      img.alt='';
      if (!local) img.classList.add('uploaded');
      img.style.setProperty('--stage-focus',s.focus+'%');
      img.src=local ? 'assets/'+s.image : s.image;
      try { await img.decode(); } catch { return; }
      return {img,s,href,copy:{title:s.title||data.title,subtitle:s.subtitle||data.subtitle}};
    }));
    const usable = prepared.filter(item=>item && (!item.href || placement(item.s.ad)));
    if (!usable.some(item=>!item.href)) return;
    const searchBox=cover.querySelector('#query');
    searchBox.dataset.editorHint='true';
    searchBox.placeholder=data.placeholder;
    for (const {img,s,href,copy} of usable) {
      cover.insertBefore(img,cover.querySelector('.cover'));
      const item=add(img,s.name,href,copy);
      if (href) expire(item,Date.parse(s.ad.until));
    }
    original.remove();
    show(scenes[0]);
    // Reserve room for the longest caption. Never move the search field on rotation.
    function measure(node, strings) {
      const probe=node.cloneNode(false);
      probe.removeAttribute('aria-live');
      probe.setAttribute('aria-hidden','true');
      probe.style.cssText='position:absolute;visibility:hidden;width:100%;min-height:0';
      node.after(probe);
      const heights=strings.map(value=>{probe.textContent=value;return probe.offsetHeight;});
      node.style.minHeight=Math.max(...heights)+'px';
      probe.remove();
    }
    function sizeText() {
      if (!cover.offsetWidth) return;
      measure(heading,scenes.map(item=>item.copy.title));
      measure(summary,scenes.map(item=>item.copy.subtitle||summary.dataset.automatic||fallbackSummary));
    }
    sizeText();
    document.fonts.ready.then(sizeText);
    if ('ResizeObserver' in window) {
      let width;
      new ResizeObserver(([entry])=>{
        if (width!==entry.contentRect.width) { width=entry.contentRect.width; sizeText(); }
      }).observe(cover);
    }
    return true;
  }
  publishedCover().catch(()=>false).then(ok=>{ if (!ok && !scenes.length) startDefault(); });

  toggle.addEventListener('click', () => { paused = !paused; hovering = false; schedule(); });
  controls.addEventListener('keydown', event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    paused = true;
    step(event.key === 'ArrowLeft' ? -1 : 1);
    active?.button.focus({preventScroll:true});
  });
  cover.addEventListener('touchstart', event => {
    touch = event.touches.length === 1 && !event.target.closest('form,button,a') ? event.touches[0] : null;
    if (touch) clearTimeout(timer);
  }, {passive:true});
  // Cancel only horizontal motion. Otherwise the browser can consume the
  // next tap as a request to stop inertial scrolling, even on a fixed cover.
  cover.addEventListener('touchmove', event => {
    if (!touch || !event.cancelable || event.touches.length !== 1) return;
    const point = event.touches[0];
    if (Math.abs(point.clientX-touch.clientX) > Math.max(8, Math.abs(point.clientY-touch.clientY)*1.5)) {
      event.preventDefault();
    }
  }, {passive:false});
  cover.addEventListener('touchend', event => {
    if (!touch) return;
    const end = event.changedTouches[0];
    const dx = end.clientX - touch.clientX, dy = end.clientY - touch.clientY;
    touch = null;
    if (Math.abs(dx) > Math.max(42, Math.abs(dy) * 1.5)) {
      paused = true;
      step(dx < 0 ? 1 : -1);
    }
    schedule();
  }, {passive:true});
  cover.addEventListener('touchcancel', () => { touch = null; schedule(); }, {passive:true});
  cover.addEventListener('pointerenter', e => { hovering = e.pointerType === 'mouse'; schedule(); });
  cover.addEventListener('pointerleave', () => { hovering = false; schedule(); });
  cover.addEventListener('focusin', event => {
    if (event.target.matches('.stage-pick:focus-visible')) paused = true;
    schedule();
  });
  cover.addEventListener('focusout', () => queueMicrotask(schedule));
  document.addEventListener('visibilitychange', schedule);
  motion.addEventListener('change', () => { if (motion.matches) { paused = true; schedule(); } });
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => { inView = entry.isIntersecting; schedule(); }).observe(cover);
  }
})();
