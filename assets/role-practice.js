// First-party exercise, shared with the offline language lesson. No I/O or app data access.
(() => {
  "use strict";
  window.mountRolePractice = function (host, rows, {listen, stop} = {}) {
    if (!Array.isArray(rows) || !rows.length || rows.some(r =>
        ![r.speaker, r.text].every(v => typeof v === "string" && v.trim()) ||
        (r.translation != null && typeof r.translation !== "string"))) return false;
    const people = [...new Set(rows.map(r => r.speaker))];
    if (people.length < 2) return false;
    const root = host.attachShadow({mode:"open"});
    const add = (parent, tag, text="") => {
      const node = document.createElement(tag);
      node.textContent = text;
      parent.append(node);
      return node;
    };
    add(root,"style",`
      :host{display:block;color:#2d2222;font:16px/1.6 system-ui,sans-serif;overflow-wrap:anywhere}
      section{padding:16px;background:var(--practice-paper,#faf6ee);border-radius:8px}
      div{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
      select,button{box-sizing:border-box;font:inherit;color:var(--practice-ink,#751e3b);background:white;
        border:1px solid currentColor;border-radius:6px;min-height:44px;padding:7px 12px;max-width:100%;cursor:pointer}
      button.primary{background:var(--practice-ink,#751e3b);color:white;border-color:transparent}
      :focus-visible{outline:3px solid #156e85;outline-offset:2px}
      small{font-size:.9rem;color:#61524b} p{margin:12px 0 6px}
      strong{display:block;white-space:pre-line;font:600 1.28rem/1.45 Georgia,serif;margin:12px 0}
      button:disabled{opacity:.55;cursor:default}
    `);
    const box=add(root,"section"), controls=add(box,"div");
    const select=add(controls,"select");
    select.setAttribute("aria-label","选择练习角色");
    for (const person of people) select.add(new Option(person,person));
    const progress=add(controls,"small"), live=add(box,"article");
    live.setAttribute("aria-live","polite");
    const lead=add(live,"p"), answer=add(live,"strong"), note=add(live,"p");
    const bar=add(box,"div");
    const button=(label,fn)=>{
      const b=add(bar,"button",label);
      b.type="button";b.onclick=fn;
      return b;
    };
    let cursor=0, shown=false, turns=[];
    const back=button("上一句",()=>move(-1));
    const reveal=button("看原文",()=>{ shown=!shown; paint(); });
    reveal.className="primary";
    const next=button("下一句",()=>move(1));
    if (listen) button("听这一句",()=>listen(turns[cursor]));
    function paint(){
      const i=turns[cursor], row=rows[i], prev=rows[i-1];
      progress.textContent=(cursor+1)+" / "+turns.length;
      lead.textContent=prev?"上一句 · "+prev.speaker+"　"+prev.text:"从第一句开始";
      answer.textContent=shown ? row.text : row.translation || row.text.split(/\s+/)[0]+" …";
      note.textContent=shown ? row.translation || "" : "轮到 "+row.speaker+" 了，试着说出原句。";
      note.hidden=!note.textContent;
      back.disabled=cursor===0;
      next.textContent=cursor===turns.length-1?"再练一轮":"下一句";
      reveal.textContent=shown?"收起原文":"看原文";
      reveal.setAttribute("aria-expanded",String(shown));
    }
    function move(step){
      if (stop) stop();
      cursor=(cursor+step+turns.length)%turns.length;
      shown=false;paint();
    }
    select.onchange=()=>{
      turns=rows.map((r,i)=>r.speaker===select.value?i:-1).filter(i=>i>=0);
      cursor=0;move(0);
    };
    select.onchange();
    return true;
  };
})();
