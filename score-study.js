// Independent page and language layers. Only a loopback review can read draft content.
(() => {
  const preview = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname)
    && new URLSearchParams(location.search).get("study") === "review";
  const make = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  function button(text, label, action) {
    const b = make("button", text);
    b.type = "button";
    b.setAttribute("aria-label", label);
    b.addEventListener("click", action);
    return b;
  }
  async function get(path, current) {
    const read = () => fetch(path, {cache:"no-store",redirect:"error"});
    let response = await read();
    // Only retry a transient gateway failure once. Never override server pacing or integrity errors.
    if ([502,503,504].includes(response.status) && !response.redirected && !response.headers.has("Retry-After")) {
      await new Promise(resolve => setTimeout(resolve,350));
      if (!current()) throw Error("Reader closed or page changed");
      response = await read();
    }
    if (!response.ok || response.redirected) throw Error("Source unavailable");
    return response;
  }

  window.openScoreStudy = async (item, excerpt) => {
    if (document.querySelector(".study-reader")) return;
    const dialog = make("dialog", "", "study-reader");
    dialog.setAttribute("aria-labelledby","study-title");
    const header = make("div", "", "study-heading");
    const title = make("h2",item.title);
    title.id = "study-title";
    const caption = make("div");
    caption.append(make("small", preview ? "中文读谱 · 待专业复核" : "OperaLab.  /  在线读谱"), title);
    const close = button("关闭", "关闭读谱", () => dialog.close());
    header.append(caption, close);
    const status = make("p", "正在载入乐谱…", "study-status");
    status.setAttribute("role","status");
    const credit = make("div", "", "study-credit");
    const source = make("a","查看谱源 ↗");
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    source.href = item.score.source_url;
    credit.append(source, make("span",item.score.attribution + "　" + item.score.territories.join(" / ") + " 公版依据"));
    dialog.append(header, status, credit);
    document.body.append(dialog);
    dialog.showModal();
    let objectURL, revision = 0;
    dialog.addEventListener("close", () => {
      revision++;
      if (objectURL) URL.revokeObjectURL(objectURL);
      dialog.remove();
    });
    try {
      const index = await (await get(preview ? ".github/study/annotations.json" : "data/study/index.json", () => dialog.open)).json();
      if (!dialog.open) return;
      const e = index.editions.find(s => s.id === item.studyId);
      if (index.version !== 1 || !e || e.file !== item.downloadUrl || e.source !== item.score.source_url
          || e.title !== item.title || e.sha256 !== item.scoreSha256 || e.pages.length !== item.scorePages
          || item.score.rights_status !== "public_domain_verified") throw Error("Different edition");
      let page = 1, zoom = 100;
      const controls = make("div","","study-controls");
      const layers = make("div","","study-layers");
      const body = make("div","","study-body");
      const viewport = make("div","","study-viewport");
      viewport.tabIndex = 0;
      viewport.setAttribute("role","region");
      viewport.setAttribute("aria-label","乐谱，可滚动查看");
      const frame = make("div","","study-frame");
      const sheet = make("div","","study-sheet");
      const img = make("img");
      const marker = make("i");
      marker.hidden = true;
      marker.setAttribute("aria-hidden","true");
      sheet.append(img);
      viewport.append(sheet);
      const notes = make("div","","study-notes");
      notes.setAttribute("role","region");
      notes.setAttribute("aria-label","本页学习资料");
      notes.tabIndex = 0;
      frame.append(viewport,marker);
      body.append(frame,notes);
      let target;
      function updatePointer() {
        if (!target || marker.hidden) return;
        const rect = img.getBoundingClientRect();
        const base = frame.getBoundingClientRect();
        const x = rect.left - base.left + target[1]*rect.width/1000;
        const y = rect.top - base.top + target[2]*rect.height/1000;
        marker.style.setProperty("--column",x+"px");
        marker.style.setProperty("--row",y+"px");
        marker.style.visibility = x<10 || y<10 || x>base.width-10 || y>base.height-10 ? "hidden" : "visible";
      }
      viewport.addEventListener("scroll",updatePointer);
      const observer = new ResizeObserver(updatePointer);
      observer.observe(frame);
      dialog.addEventListener("close",()=>observer.disconnect(),{once:true});
      credit.before(controls,layers,body);
      const number = make("span");
      number.setAttribute("aria-live","polite");
      const prev = button("‹","上一页",()=>load(page-1));
      const next = button("›","下一页",()=>load(page+1));
      const smaller = button("−","缩小",()=>scale(zoom-50));
      const fit = button("100%","恢复页宽",()=>scale(100));
      const larger = button("＋","放大",()=>scale(zoom+50));
      if (e.pages.length > 1) controls.append(prev,number,next);
      controls.append(smaller,fit,larger);
      const toggles = {};
      function layer(key,label,available,on=true) {
        const node = make("label");
        const box = make("input");
        box.type = "checkbox";
        box.checked = available && on;
        box.disabled = !available;
        box.name = key;
        box.onchange = render;
        node.append(box, label);
        if (!available) node.title = "此版本暂未收录";
        layers.append(node);
        toggles[key] = box;
      }
      layers.hidden = !e.terms.length && !e.phrases.length;
      layer("original","原谱",true);
      layer("terms","中文术语",!!e.terms.length);
      layer("lyrics","中文歌词",!!e.phrases.length);
      layer("ipa","IPA",e.phrases.some(r => r.ipa),false);
      layer("detail","学习笔记",!!e.intro,false);
      const verse = make("select");
      verse.setAttribute("aria-label","选择歌词段落");
      verse.add(new Option("全部段落",""));
      const partName = row => row.section || "第 "+row.verse+" 段";
      const sections = new Map();
      for (const row of e.phrases) {
        const key = String(row.verse);
        if (!sections.has(key)) {
          sections.set(key,row.at[0][0]);
          verse.add(new Option(partName(row),key));
        }
      }
      if (sections.size > 1) layers.append(verse);
      verse.onchange = () => {
        const start = sections.get(verse.value);
        if (start && start !== page) load(start);
        else render();
      };
      function scale(value) {
        zoom = Math.min(300,Math.max(100,value));
        sheet.style.width = zoom+"%";
        smaller.disabled = zoom === 100;
        larger.disabled = zoom === 300;
        fit.textContent = zoom+"%";
        fit.setAttribute("aria-label",zoom+"% · 恢复页宽");
        updatePointer();
        if (zoom === 100) viewport.scrollTo(0,0);
      }
      function focusPoint([,x,y], b) {
        for (const active of notes.querySelectorAll("[aria-current]")) active.removeAttribute("aria-current");
        b.setAttribute("aria-current","true");
        marker.hidden = false;
        target = [page,x,y];
        if (zoom < 150) scale(150);
        viewport.scrollTo(sheet.offsetWidth*x/1000 - viewport.clientWidth/2,
                          sheet.offsetHeight*y/1000 - viewport.clientHeight/2);
        updatePointer();
      }
      function locations(block, anchors, name, repeats=[]) {
        if (!toggles.original.checked) return;
        const row = make("div","","study-locations");
        anchors.forEach((point,i) => {
          if (point[0] !== page) return;
          const label = repeats.includes(i+1) ? "重唱此句" : i === 0 ? "定位原谱" : "接续 "+i;
          const b = button(label, label+" · "+name, () => focusPoint(point,b));
          row.append(b);
        });
        block.append(row);
      }
      function render() {
        marker.hidden = true;
        frame.hidden = !toggles.original.checked;
        for (const b of [larger,smaller,fit]) b.hidden = frame.hidden;
        notes.replaceChildren();
        const detail = toggles.detail.checked;
        const showPhrases = toggles.lyrics.checked || toggles.ipa.checked || detail;
        verse.hidden = !showPhrases;
        const phrases = e.phrases.filter(r=>r.at.some(a=>a[0]===page));
        if (!showPhrases || !phrases.some(r=>String(r.verse)===verse.value)) verse.value = "";
        const termNotes = document.createDocumentFragment();
        if (detail) notes.append(make("p",e.intro,"study-intro"));
        if (detail && preview) {
          for (const question of e.questions || []) notes.append(make("p","待核对 · "+question,"study-hint"));
        }
        if (toggles.terms.checked) {
          for (const mark of e.terms.filter(m=>m.at[0]===page)) {
            const term = index.terms[mark.term];
            const block = make("section");
            block.append(make("small",mark.part+" · "+term.category),make("h3",term.original+"　"+term.zh),
                         make("p",term.explanation));
            if (detail) {
              if (mark.context) block.append(make("p",mark.context));
              block.append(make("p",term.ambiguity,"study-hint"));
            }
            locations(block, [mark.at], term.original);
            termNotes.append(block);
          }
        }
        if (!verse.value) notes.append(termNotes);
        if (showPhrases) {
          for (const row of phrases) {
            if (verse.value && String(row.verse)!==verse.value) continue;
            const block = make("section");
            block.append(make("small",partName(row)+" · "+row.role), make("h3",row.source));
            if (toggles.ipa.checked && row.ipa) block.append(make("p",row.ipa));
            if (toggles.lyrics.checked) block.append(make("p","直译　"+row.literal),make("p","意译　"+row.translation));
            if (detail) block.append(make("p",row.note,"study-hint"));
            locations(block,row.at,row.source,row.repeatAt);
            notes.append(block);
          }
        }
        if (verse.value) notes.append(termNotes);
        if (frame.hidden && !notes.childElementCount) notes.append(make("p","请选择要阅读的图层。"));
        notes.hidden = !notes.childElementCount;
        body.classList.toggle("study-single",frame.hidden || notes.hidden);
        notes.scrollTop = 0;
      }
      async function load(n) {
        const token = ++revision;
        page = n;
        prev.disabled = page === 1;
        next.disabled = page === e.pages.length;
        number.textContent = page+" / "+e.pages.length;
        status.textContent = "正在载入第 "+page+" 页…";
        img.removeAttribute("src");
        img.alt = e.title+" · 第 "+page+" 页";
        body.hidden = true;
        scale(100);
        try {
          const info = e.pages[n-1];
          if (!/^data\/study\/[a-z0-9-]+\.png$/.test(info.image)) throw Error("Invalid page");
          const blob = await (await get(info.image, () => dialog.open && revision === token)).blob();
          const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256",await blob.arrayBuffer()));
          if (Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("") !== info.sha256) throw Error("Image mismatch");
          if (revision !== token) return;
          if (objectURL) URL.revokeObjectURL(objectURL);
          objectURL = URL.createObjectURL(blob);
          img.src = objectURL;
          await img.decode();
          if (revision !== token) return;
          status.textContent = "";
          render();
          body.hidden = false;
          viewport.scrollTo(0,0);
        } catch {
          if (revision === token) {
            status.textContent = "此页未能核实，请查看谱源或";
            status.append(button("重试","重试载入本页",()=>load(n)));
          }
        }
      }
      // Only local review copies can deep-link an exercise to a draft phrase.
      const start = preview && excerpt && e.phrases.find(row =>
        row.verse === excerpt.verse && row.role === excerpt.role && row.source === excerpt.source);
      if (start) verse.value = String(start.verse);
      await load(start ? start.at[0][0] : 1);
      if (start && dialog.open && !body.hidden) {
        const block = Array.from(notes.querySelectorAll("section")).find(s =>
          s.querySelector("h3")?.textContent === start.source);
        const locator = block?.querySelector(".study-locations button");
        if (locator) {
          locator.click();
          notes.scrollTop = block.getBoundingClientRect().top - notes.getBoundingClientRect().top;
        }
      }
    } catch {
      status.textContent = "暂时无法核对这个版本，请查看谱源或返回曲目打开 PDF。";
    }
  };
})();
