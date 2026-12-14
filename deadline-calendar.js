// Local RFC 5545 export. No account, server or tracking.
function deadlineCalendar(title, deadline, url, now=new Date()){
  const utc=d=>d.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
  const text=s=>s.replace(/\\/g,'\\\\').replace(/\r\n?|\n/g,'\\n').replace(/[,;]/g,'\\$&');
  const fold=s=>{
    let line='',bytes=0;
    for(const c of s){
      const size=new TextEncoder().encode(c).length;
      if(bytes+size>75){line+='\r\n ';bytes=1;}
      line+=c;bytes+=size;
    }
    return line;
  };
  const day=/^\d{4}-\d{2}-\d{2}$/.test(deadline);
  const start=day?'DTSTART;VALUE=DATE:'+deadline.replaceAll('-',''):'DTSTART:'+utc(new Date(deadline));
  let hash=2166136261;
  for(const c of url+title)hash=Math.imul(hash^c.codePointAt(0),16777619);
  return ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//OperaLab//Application deadlines//ZH',
    'BEGIN:VEVENT','UID:'+(hash>>>0)+'@operalirico.github.io','DTSTAMP:'+utc(now),start,
    'SUMMARY:'+text('申请截止 · '+title),'DESCRIPTION:'+text((day?'仅公布截止日期。':'')+'请核对官方公告，日历不会自动同步更改。\n'+url),
    'BEGIN:VALARM','TRIGGER:-P1D','ACTION:DISPLAY','DESCRIPTION:明天申请截止','END:VALARM',
    'END:VEVENT','END:VCALENDAR',''].map(fold).join('\r\n');
}
function calendarLink(title,deadline,url,style){
  if(!deadline||!Number.isFinite(Date.parse(deadline)))return '';
  const link=document.createElement('a');
  link.href='data:text/calendar;charset=utf-8,'+encodeURIComponent(deadlineCalendar(title,deadline,url));
  link.download='OperaLab-'+deadline.slice(0,10)+'.ics';
  link.className=style;
  link.textContent='下载截止日历';
  link.title='导入后请核对提醒设置，改期不会自动同步';
  return link.outerHTML;
}
