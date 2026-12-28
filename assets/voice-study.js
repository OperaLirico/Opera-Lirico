// Gray's figures are static. All coordinates refer to the unchanged public-domain plates.
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const set = (id, value) => {byId(id).textContent = value;};
  const link = (id, text, href) => {set(id, text); byId(id).href = href;};
  const isAtlas = Boolean(byId('organChooser'));
  const bind = (key, fn) => {
    const buttons = all('[data-'+key+']');
    const activate = value => {
      for (const b of buttons) b.setAttribute('aria-pressed',String(b.dataset[key] === value));
      fn(value);
    };
    for (const b of buttons) b.onclick = () => activate(b.dataset[key]);
    return activate;
  };
  const figures = {
    994:[600,861,'头颈部正中矢状面'],970:[550,527,'心肺 · 前面观'],391:[600,530,'膈肌 · 下面观'],
    965:[400,500,'肺和胸膜的体表投影'],392:[519,650,'腹外斜肌 · 侧面观'],
    957:[361,600,'喉外侧面 · 肌肉附着处'],958:[363,500,'喉内肌 · 后面观'],959:[404,600,'喉内肌 · 侧面观'],
    956:[450,354,'喉口上面观，会厌位于图上方'],960:[489,600,'喉内肌上面观，甲状软骨前角位于图下方']
  };
  // Never show new landmarks on top of a previous or missing plate.
  function watchPlate(img, frame, controls) {
    const message = document.createElement('p');
    message.setAttribute('role','status');
    message.textContent = '图版暂时无法载入。可点击下方图号查看原图。';
    message.hidden = true;
    frame.after(message);
    const update = () => {
      const ready = img.complete && img.naturalWidth > 0;
      frame.hidden = img.complete && !ready;
      frame.style.visibility = ready ? '' : 'hidden';
      message.hidden = !frame.hidden;
      for (const id of controls) byId(id).disabled = !ready;
    };
    img.onload = img.onerror = update;
    update();
    return update;
  }
  const plate = byId('plateImage'), upper = byId('upperView');
  const refreshPlate = watchPlate(plate,byId('art'),['labels','enlarge']);
  const refreshUpper = upper && watchPlate(upper,upper,['expandView']);
  function showFigure(n, img, source) {
    const [w,h,label] = figures[n];
    img.width = w;
    img.height = h;
    img.alt = label;
    const path = 'assets/anatomy/Gray'+n+'.png';
    if (img.getAttribute('src') !== path || (img.complete && !img.naturalWidth)) img.src = path;
    if (img===plate) refreshPlate();
    else refreshUpper();
    link(source,'Gray · Fig. '+n+' ↗','https://commons.wikimedia.org/wiki/File:Gray'+n+'.png');
    if (img.id === 'plateImage') {
      byId('art').style.setProperty('--ratio',w/h);
      set('plateLabel',label);
    }
  }
  function mark(node,x,y,side) {
    if (!node.querySelector('span')) {
      const label = document.createElement('span');
      label.textContent = node.textContent;
      node.replaceChildren(label);
    }
    node.style.setProperty('--x',x+'%');
    node.style.setProperty('--y',y+'%');
    node.className = 'callout '+side;
  }
  function labels(on) {
    byId('landmarks').hidden = !on;
    byId('labels').setAttribute('aria-pressed',String(on));
    set('labels',on?'隐藏标注':'显示标注');
  }
  byId('labels').onclick = () => labels(byId('landmarks').hidden);

  const dialog = byId('lightbox'), enlarged = byId('zoomImage');
  let scale = 1;
  function zoom(n) {
    scale = Math.max(1,Math.min(4,n));
    enlarged.style.width = scale*100+'%';
    byId('less').disabled = scale===1;
    byId('more').disabled = scale===4;
    set('fit',scale*100+'%');
    byId('fit').setAttribute('aria-label',scale*100+'%，还原大小');
    enlarged.parentElement.scrollLeft = (enlarged.scrollWidth-enlarged.parentElement.clientWidth)/2;
  }
  function expand(img) {
    enlarged.src = img.src;
    enlarged.alt = img.alt;
    set('zoomTitle',img.alt);
    dialog.showModal();
    zoom(1);
    enlarged.parentElement.scrollTop = 0;
  }
  byId('enlarge').onclick = () => expand(byId('plateImage'));
  byId('less').onclick = () => zoom(scale-1);
  byId('more').onclick = () => zoom(scale+1);
  byId('fit').onclick = () => zoom(1);
  byId('closeImage').onclick = () => dialog.close();

  // Coordinates use percent of the original image, not the responsive frame.
  const organs = {
    nose:[994,62,24,'right','nasal_cavity','鼻腔','Nasal cavity',
      '鼻腔在硬腭上方，向后与鼻咽相通。鼻腔外侧壁上有卷曲的鼻甲，鼻甲下方是鼻道。',
      '面部朝右，沿鼻孔向左看。图中三条近乎平行的弧线表示鼻甲与鼻道的关系。',
      '唱到 /m/、/n/ 等鼻辅音时，软腭与咽壁之间留有通道，鼻腔参与共鸣。'],
    palate:[994,44,40,'left','soft_palate','软腭','Soft palate',
      '口腔顶部的前段有骨性支架，称硬腭。其后可活动的肌性部分是软腭，正中末端为悬雍垂。',
      '从上门齿沿着口腔顶部向后看，硬腭后方朝下弯曲的部分标作 Soft palate。',
      '软腭和咽壁一起调节口咽与鼻咽之间的通道。唱口元音和鼻辅音时，通道的开度会改变。'],
    tongue:[994,60,51,'right','tongue_body','舌体','Body of the tongue',
      '舌体位于口腔内。舌内肌改变舌的形状，舌外肌参与改变舌的位置，二者协同构音。',
      '舌背朝向上腭。沿舌面向左下方追踪，可以看到舌根与会厌之间的凹陷。',
      '从 /i/ 唱到 /a/ 时，即使音高保持不变，舌位、下颌开度和声道的共振特性也会改变。'],
    pharynx:[994,40,55,'left','pharynx','咽部','Pharynx',
      '咽位于鼻腔、口腔和喉的后方，自上而下分为鼻咽、口咽和喉咽。',
      '图左是颈椎，图右是口腔。舌根与咽后壁之间较暗的通道是口咽。',
      '咽腔与口腔相连。舌根、咽壁和喉的位置改变时，声道的形状及其共振频率也会变化。'],
    larynx:[994,51,76,'right','true_vocal_fold','喉与声带','Larynx and vocal folds',
      '声带前端附着在甲状软骨内侧，后端连到杓状软骨的声带突。两侧声带之间的开口叫声门裂。',
      '从气管沿喉腔向上找。下方的皱襞是真声带，上方是前庭襞，两者之间的凹陷是喉室。',
      '发元音时，声带在气流与组织弹性的共同作用下振动。咽腔和口腔的形状会进一步改变声音的频谱。'],
    trachea:[994,46,90,'left','trachea','气管','Trachea',
      '气管从环状软骨下缘向下延伸，在胸腔内分为左右主支气管。软骨环支撑气管壁。',
      '图下方标有 Trachea 的管道向上通到喉，后方靠近颈椎的是食管。',
      '吸气时空气经气管进入肺。发声时气流方向相反，从肺经气管到达声带下方。'],
    lungs:[970,18,59,'left','lungs','肺','Lungs',
      '左右肺分居胸腔两侧。肺随胸廓扩张而膨胀，肺组织本身有弹性回缩的趋势。',
      '这是前面观，图左是人体的右肺。两肺之间可见心脏与大血管。',
      '唱同一个长音时，肺容积会逐渐减小。呼吸肌调节胸廓运动，配合声门的阻力，使气流满足乐句需要。'],
    diaphragm:[391,78,43,'right','diaphragm','膈肌','Diaphragm',
      '膈肌分隔胸腔与腹腔。它是主要的吸气肌，收缩时穹隆下降，胸腔容积增大。',
      '从腹腔向上看，红色肌纤维由肋缘等处向中央较浅的腱性区域汇聚。',
      '乐句开始时，吸气肌的活动可以减缓胸肺系统的弹性回缩。随着肺容积下降，呼吸肌的配合会改变。'],
    ribs:[965,79,46,'right','external_intercostal','胸廓与肋间肌','Thoracic cage and intercostal muscles',
      '肋骨与胸椎、胸骨及肋软骨共同围成胸廓。相邻肋骨之间的肌肉参与呼吸。',
      '沿相邻的两根肋骨辨认肋间隙。图中着色区表示肺与胸膜的体表投影，未画出各层肋间肌。',
      '吸气时肋骨运动可增加胸廓的前后径和横径。乐句中的胸廓运动随气量和发声需要而变。'],
    abdomen:[392,55,50,'right','abdominal_muscles','腹壁肌群','Abdominal muscles',
      '腹外斜肌、腹内斜肌、腹横肌及腹直肌共同构成前外侧腹壁的肌肉部分。',
      '这是躯干侧面。沿肋骨下缘向前下方追踪，图中呈扇形展开的是腹外斜肌。',
      '腹壁肌群收缩可以提高腹内压，参与主动呼气。歌唱时的参与程度随肺容积、音量和乐句长度而变。']
  };
  const modes = {
    pca:[958,23,63,'left','posterior_cricoarytenoid_muscle','环杓后肌','Posterior cricoarytenoid',
      '吸气时，两侧声带向外分开，声门裂变宽。环杓后肌是唯一能使声带外展的喉内肌。',
      '从气管向上看，环状软骨后面有左右两片扇形肌肉。肌纤维向外上方汇聚，止于杓状软骨的肌突。',
      '肌肉收缩时牵动肌突，使杓状软骨旋转。与声带相连的声带突向外移，左右声带随之分开。'],
    lca:[959,62,58,'right','lateral_cricoarytenoid_muscle','环杓侧肌','Lateral cricoarytenoid',
      '准备发声时，环杓侧肌帮助左右声带的膜部向中线靠拢。它与环杓后肌对声带位置的作用方向相反。',
      '图右为前方。找到气管上方的环状软骨，沿标有 Lateralis 的斜行肌束向左上方追踪至杓状软骨。',
      '环杓侧肌牵动肌突，使声带突向内转。声门裂前部因此变窄，后部的合拢还需要杓间肌参与。'],
    ia:[958,37,44,'left','interarytenoid_muscle','杓间肌','Interarytenoid muscles',
      '杓间肌连接左右杓状软骨，使两块软骨相互靠近，帮助声门裂的后部闭合。',
      '从后方看，左右环杓后肌上方有交叉的肌束。表层的杓斜肌呈交叉走向，深层的杓横肌横向延伸。',
      '环杓侧肌主要使声带突向内转，杓间肌则使两侧杓状软骨靠近。这两种运动在发声时相互配合。'],
    ta:[959,65,49,'right','thyroarytenoid_muscle','甲杓肌','Thyroarytenoid',
      '甲杓肌沿声带的长轴走行。它收缩时可使声带缩短、增厚，还会改变声带体的刚度。',
      '图中部标有 Thyreo-arytænoideus 的肌束从甲状软骨内侧延伸到杓状软骨。肌束下方可见环杓侧肌。',
      '甲杓肌与环甲肌共同调节振动条件。声带长度、组织刚度和参与振动的质量都会影响基频，单靠长度不能判断音高。'],
    ct:[957,47,68,'right','cricothyroid_muscle','环甲肌','Cricothyroid',
      '环甲肌位于喉的前外侧，连接环状软骨与甲状软骨。收缩时可拉长声带，通常有助于提高基频。',
      '图右为前方。先找甲状软骨下缘与气管上方的环状软骨，再看跨越两者的扇形肌束。',
      '环甲肌使两块软骨发生相对倾转，声带前后附着点之间的距离增大。这个动作与声带向内靠拢可以同时发生。']
  };
  function show(key) {
    const [fig,x,y,side,id,zh,en,summary,note,role] = (isAtlas?organs:modes)[key];
    showFigure(fig,byId('plateImage'),'plateCredit');
    if (isAtlas) {
      byId('organChooser').value = key;
      for (const pin of all('[data-pin]')) {
        const name = pin.dataset.pin;
        const [n,px,py,edge] = organs[name];
        pin.hidden = n!==fig;
        pin.setAttribute('aria-pressed',String(name===key));
        mark(pin,px,py,edge);
      }
      set('organTitle',zh);
      set('organEnglish',en);
      set('organSummary',summary);
      set('reading',note);
      set('organRole',role);
      link('termLink','查阅词条 →','voice-lab.html?id='+id);
      if (fig!==994 || key==='trachea') link('organLink','对照呼吸状态 ↓','#breath');
      else link('organLink','看喉部机制 →','larynx-mechanism.html');
    } else {
      set('target',key.toUpperCase());
      mark(byId('target'),x,y,side);
      byId('target').hidden = false;
      set('modeTitle',zh);
      set('muscleName',en);
      set('action',summary);
      set('mechanismObservationText',note);
      set('movement',role);
      link('muscleLink','查阅'+zh+' →','voice-lab.html?id='+id);
    }
    const url = new URL(location.href);
    const param = isAtlas?'organ':'mode';
    if (url.searchParams.get(param)!==key && (url.searchParams.has(param)||key!==(isAtlas?'larynx':'pca'))) {
      url.searchParams.set(param,key);
      history.replaceState(null,'',url);
    }
  }
  const query = new URLSearchParams(location.search);
  if (isAtlas) {
    const picker = byId('organChooser');
    const select = key => {labels(true);show(key);};
    for (const pin of all('[data-pin]')) pin.onclick = () => select(pin.dataset.pin);
    picker.onchange = () => select(picker.value);
    const step = n => select(picker.options[(picker.selectedIndex+n+picker.length)%picker.length].value);
    byId('prevOrgan').onclick = () => step(-1);
    byId('nextOrgan').onclick = () => step(1);
    select(Object.hasOwn(organs,query.get('organ'))?query.get('organ'):'larynx');
    const states = {
      inhale:['膈肌收缩，穹隆下降，胸腔上下径增大。','肋骨上提，胸廓扩张，肺随之膨胀。','声带外展，空气经鼻腔或口腔、咽、喉和气管进入肺。'],
      exhale:['吸气肌活动减少，膈肌逐渐回升。','胸肺系统的弹性回缩使胸腔容积减小。','空气从肺经气管和开放的声门裂排出。'],
      phonate:['在较大肺容积时，吸气肌仍可保持部分活动，减缓回缩。','肋间肌和腹肌等协调调节呼气，参与程度随乐句变化。','声带靠拢，适当的气流与组织弹性相互作用，维持声带振动。']
    };
    bind('breath',key=>['diaphragm','ribcage','air'].forEach((id,i)=>set(id,states[key][i])))('inhale');
  } else {
    bind('mode',key=>{labels(true); show(key);})(Object.hasOwn(modes,query.get('mode'))?query.get('mode'):'pca');
    const overview = byId('upperView');
    const first = byId('viewNote').textContent;
    bind('view',key=>{
      showFigure(key,overview,'upperSource');
      set('viewNote',key==='956'?first:'这张深层解剖图的前后方向与上一张相反。图上方是成对的杓状软骨，图下方是甲状软骨前角。声韧带从前角内侧向后延伸至左右声带突。');
    });
    byId('expandView').onclick = () => expand(overview);
  }
  // An external viewer is optional. Opening the reference drawer never requests it.
  const models = {
    head:['https://sketchfab.com/3d-models/midsagittal-section-of-human-head-5c477a85bdf34ec6b66b20c02862360f','头颈正中矢状面标本，可对照鼻腔、口腔、咽腔与颈椎。','UBC Medicine · Educational Media'],
    pharynx:['https://sketchfab.com/3d-models/pharynx-and-floor-of-mouth-b262c70bf9bd49c2a5428581b754f24b','咽与口底的教学模型，可查看舌根与咽壁的空间关系。','University of Dundee · Eve Laws / CAHID'],
    larynx:['https://sketchfab.com/3d-models/anatomy-of-the-larynx-a00bc73a303c46248db6a13a88b23404','喉软骨教学模型，可从不同方向观察甲状软骨、环状软骨与杓状软骨。','University of Dundee · BodyParts3D'],
    respiratory:['https://sketchfab.com/3d-models/respiratory-system-a7ac43a140644662a9b896b8a8a10f57','呼吸系统教学模型，可查看双肺与气管分支。','Vikrama Raghuraman · CC BY'],
    diaphragm:['https://sketchfab.com/3d-models/human-diaphragm-b62b76467c6948fbb735c78c0c428d65','膈肌教学模型，可旋转观察膈肌的穹隆形态。','Devden · CC BY'],
    specimen:['https://sketchfab.com/3d-models/human-larynx-9cb56f0a20654072810a12959b812632','人体喉部标本的数字模型，可对照喉、咽、气管和食管的相对位置。','UBC Medicine · Educational Media / HIVE'],
    muscles:['https://sketchfab.com/3d-models/larynx-with-muscles-and-ligaments-3b247ff11b104e24acbb1c453f5bad46','喉部医学教学模型，可观察软骨、韧带和喉内肌的附着位置。','University of Dundee · Eve Laws / CAHID'],
  };
  const viewer = byId(isAtlas?'anatomyModelFrame':'larynxModelFrame');
  const launch = byId('loadModel');
  function unload() {
    viewer.hidden = true;
    viewer.removeAttribute('src');
    launch.hidden = false;
  }
  function model(key) {
    unload();
    const [url,caption,author] = models[key];
    byId('openModel').href = url;
    set(isAtlas?'modelCaption':'larynxModelCaption',caption);
    set('modelCredit',author);
    viewer.title = author+' · '+caption;
    launch.onclick = () => {
      viewer.src = 'https://sketchfab.com/models/'+url.split('-').pop()+'/embed?autostart=1';
      launch.hidden = true;
      viewer.hidden = false;
      viewer.focus();
    };
  }
  const modelButtons = all(isAtlas?'[data-model]':'[data-larynx-model]');
  function choose(button) {
    for (const b of modelButtons) b.setAttribute('aria-pressed',String(b===button));
    model(button.dataset.model||button.dataset.larynxModel);
  }
  for (const b of modelButtons) b.onclick = () => choose(b);
  choose(modelButtons[0]);
  byId('modelStudy').ontoggle = event => {if (!event.target.open) unload();};
})();
