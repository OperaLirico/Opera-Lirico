// One complete document per version. Publishing only changes the public key after
// validation, so an unavailable upload or an unfinished draft cannot break the cover.
export {editorHTML} from './home-editor.mjs';
const pictures=['teatro.webp','piano.webp','arena.webp'];
const defaults={
  title:'意大利古典音乐机会', subtitle:'', placeholder:'搜索试镜、声部、城市或院校',
  slides:pictures.map((image,i)=>({image,name:['剧院舞台','晨光中的琴房','露天歌剧之夜'][i],
    title:'',subtitle:'',focus:[77,67,77][i]}))
};
const keys={draft:'cover:draft',live:'cover:live',previous:'cover:previous'};
const MAX_BODY=1600000;

class Invalid extends Error {}
function text(value,limit,required=false){
  if(typeof value!=='string' || (required&&!value.trim()) || [...value].length>limit ||
     /[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(value)) throw new Invalid('文字为空、过长或含不可见控制字符');
  return value.trim();
}

// Only accept the bounded JPEG exported by the cropper. Never accept remote
// image URLs, SVG, a submitted MIME header, or user-specified HTML.
function picture(value){
  if(pictures.includes(value))return value;
  const prefix='data:image/jpeg;base64,';
  const invalid=new Invalid('图片格式有误，请重新选择图片');
  if(typeof value!=='string'||value.length>375000||!value.startsWith(prefix))throw invalid;
  let bytes;
  try {bytes=atob(value.slice(prefix.length));} catch {throw invalid;}
  const at=i=>bytes.charCodeAt(i), word=i=>at(i)*256+at(i+1);
  if(word(0)!==0xffd8 || word(bytes.length-2)!==0xffd9)throw invalid;
  let frame=false;
  for(let i=2;i+4<bytes.length;){
    if(at(i)!==255)throw invalid;
    const type=at(i+1), n=word(i+2);
    if(type===0xda && frame && i+n+4<bytes.length)return value;
    if(n<2 || i+n+2>=bytes.length)throw invalid;
    if(type===0xc0||type===0xc2){
      const h=word(i+5), w=word(i+7);
      if(frame || n<11 || w!==3*h || w<600 || w>2160)throw invalid;
      frame=true;
    }
    i+=n+2;
  }
  throw invalid;
}

function sanitize(content,publishing){
  if(!Array.isArray(content?.slides)||content.slides.length<1||content.slides.length>4)
    throw new Invalid('首页可放 1 到 4 张图片');
  const slides=content.slides.map(item=>{
    if(!Number.isInteger(item?.focus)||item.focus<0||item.focus>100)throw new Invalid('请检查手机取景位置');
    const slide={image:picture(item.image),focus:item.focus,name:text(item.name,12,true),
      title:text(item.title,14),subtitle:text(item.subtitle,36)};
    if(item.ad!=null){
      let url;
      try{url=new URL(item.ad.url);}catch{}
      if(!url||url.protocol!=='https:'||url.username||url.password||url.href.length>1000)
        throw new Invalid('合作链接需使用不含账号密码的 HTTPS 网址');
      const until=item.ad.until;
      const date=new Date(until);
      if(typeof until!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(until)||
         !Number.isFinite(+date)||date.toISOString().replace('.000Z','Z')!==until||
         (publishing && +date<=Date.now()))throw new Invalid('请为广告设置有效的结束时间');
      slide.ad={url:url.href,until};
    }
    return slide;
  });
  if(!slides.some(item=>!item.ad))throw new Invalid('请至少保留一张普通图片，广告到期后仍能展示');
  return {title:text(content.title,14,true),subtitle:text(content.subtitle,36),
    placeholder:text(content.placeholder,24,true),slides};
}

export async function getHome(kv,json){
  const headers={'Access-Control-Allow-Origin':'*','Cache-Control':'public, max-age=60','X-Robots-Tag':'noindex'};
  try{
    // Do not touch drafts or history on the public path.
    const live=await kv.get(keys.live,'json');
    if(!live)return json(null,200,headers);
    const {title,subtitle,placeholder,slides}=live.content;
    return json({title,subtitle,placeholder,slides:slides.filter(s=>!s.ad||Date.parse(s.ad.until)>Date.now())},200,headers);
  }catch{return json(null,503,{'Access-Control-Allow-Origin':'*'});}
}

async function readBody(request){
  if(!/^application\/json(?:;|$)/i.test(request.headers.get('Content-Type')||''))throw new Invalid('请使用 JSON 提交');
  if(!request.body || Number(request.headers.get('Content-Length'))>MAX_BODY)throw new Invalid('提交内容过大或为空');
  const reader=request.body.getReader(), chunks=[];
  let size=0;
  while(true){
    const {value,done}=await reader.read();
    if(done)break;
    size+=value.byteLength;
    if(size>MAX_BODY){await reader.cancel();throw new Invalid('请缩小图片后重试');}
    chunks.push(value);
  }
  try{return await new Response(new Blob(chunks)).json();}catch{throw new Invalid('无法读取提交内容');}
}

export async function editHome(request,kv,json){
  if(!kv)return json({error:'后台存储尚未连接'},503);
  try{
    if(request.method==='GET'){
      const [live,draft,previous]=await Promise.all([keys.live,keys.draft,keys.previous].map(k=>kv.get(k,'json')));
      return json({defaults,live,draft,previous});
    }
    if(request.method!=='POST')return json({error:'请求方式不支持'},405);
    const {action,revision,content}=await readBody(request);
    if(!['draft','publish'].includes(action))throw new Invalid('未知操作');
    const publish=action==='publish';
    const key=publish?keys.live:keys.draft;
    const prior=await kv.get(key,'json');
    if((prior?.revision??null)!==revision)
      return json({error:'其他窗口已更新此版本。请刷新后核对，再继续编辑。'},409);
    const record={content:sanitize(content,publish),revision:crypto.randomUUID(),savedAt:new Date().toISOString()};
    if(publish && prior)await kv.put(keys.previous,JSON.stringify(prior));
    await kv.put(key,JSON.stringify(record));
    return json({revision:record.revision,savedAt:record.savedAt});
  }catch(error){
    if(error instanceof Invalid)return json({error:error.message},400);
    return json({error:'存储暂时不可用，请稍后重试'},503);
  }
}
