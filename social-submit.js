(() => {
  const form=document.getElementById('tipForm');
  if(!form)return;
  const send=form.querySelector('button'), result=document.getElementById('tipResult');
  const endpoint=new URL('/api/social/tips',window.OPERA_LIRICO_CONFIG.subscribeEndpoint);
  async function compress(file){
    if(!file)return '';
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>10*1024*1024)
      throw Error('请选择 10 MB 以内的 JPG、PNG 或 WebP 图片。');
    let image;
    try{image=await createImageBitmap(file);}catch{throw Error('无法打开这张图片，请换一张截图。');}
    try{
      const scale=Math.min(1,1600/Math.max(image.width,image.height));
      const canvas=document.createElement('canvas');
      canvas.width=Math.round(image.width*scale);
      canvas.height=Math.round(image.height*scale);
      const ctx=canvas.getContext('2d');
      ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(image,0,0,canvas.width,canvas.height);
      for(const quality of [.86,.74,.58]){
        const data=canvas.toDataURL('image/jpeg',quality).split(',')[1];
        if(data&&data.length<=550000)return data;
      }
      throw Error('图片太大，请裁掉公告以外的部分再试。');
    }finally{image.close();}
  }
  send.disabled=false;
  form.addEventListener('submit',async e=>{
    e.preventDefault();
    if(send.disabled)return;
    const url=document.getElementById('tipUrl').value.trim(),text=document.getElementById('tipText').value.trim();
    const file=document.getElementById('tipPoster').files[0];
    const consent=document.getElementById('tipConsent').checked,hp=document.getElementById('tipWebsite').value;
    if(!url&&!file&&text.length<10){result.textContent='请贴上原帖链接，或提供海报、至少十个字的招募原文。';return;}
    send.disabled=true;
    result.textContent='正在提交…';
    try{
      const poster=await compress(file);
      const response=await fetch(endpoint,{method:'POST',credentials:'omit',redirect:'error',
        signal:AbortSignal.timeout(25000),headers:{'Content-Type':'application/json'},
        body:JSON.stringify({url,text,poster,hp,consent})});
      if(!response.ok){
        const {error}=await response.json();
        if(error==='invalid_url')throw Error('请使用 Instagram 或 Facebook 的 https 原帖链接。');
        if(response.status===429)throw Error('刚才提交得有点频繁，请十分钟后再试。');
        throw Error('暂时无法提交，请稍后再试。');
      }
      form.reset();
      result.textContent='收到了，谢谢分享。我们会对照主办方的简章核实。';
    }catch(error){
      result.textContent=error.name==='Error'?error.message:'提交没有完成。请检查网络后重试。';
    }finally{send.disabled=false;}
  });
})();
