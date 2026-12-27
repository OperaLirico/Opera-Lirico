/* The first scene is in index.html so the cover also works without JavaScript.
   Additional scenes use local WebP files. See docs/home-stage.md for paid placements. */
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

  function add(img, name, href) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'stage-pick';
    button.setAttribute('aria-label', '切换到' + (href ? '广告 · ' : '') + name);
    button.hidden = true;
    controls.append(button);
    // Keep the original cover first even if another file loads faster.
    const item = {img, button, name, href, ready:scenes.length === 0};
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

  add(cover.querySelector('img.stage'), '剧院舞台');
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
