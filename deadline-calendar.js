// Local RFC 5545 export. No account, server or tracking.
function deadlineCalendar(title, deadline, url, now=new Date(), session=''){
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
    'SUMMARY:'+text(['报名截止',title,session].filter(Boolean).join(' · ')),
    'DESCRIPTION:'+text([session,day?'主办方只公布了截止日期。':'','如有改期，日历不会自动更新。',url].filter(Boolean).join('\n')),
    'BEGIN:VALARM','TRIGGER:-P1D','ACTION:DISPLAY','DESCRIPTION:'+text([title,session,'明天报名截止'].filter(Boolean).join(' · ')),'END:VALARM',
    'END:VEVENT','END:VCALENDAR',''].map(fold).join('\r\n');
}
function calendarLink(title,deadline,url,style,session=''){
  if(!deadline||!Number.isFinite(Date.parse(deadline)))return '';
  const link=document.createElement('a');
  link.href='data:text/calendar;charset=utf-8,'+encodeURIComponent(deadlineCalendar(title,deadline,url,new Date(),session));
  link.download='OperaLab-'+deadline.slice(0,10)+'.ics';
  link.className=style;
  link.textContent='添加到日历';
  link.title='下载报名提醒（.ics），改期不会自动更新';
  link.setAttribute('aria-label',['添加到日历',title,session].filter(Boolean).join('，'));
  return link.outerHTML;
}
