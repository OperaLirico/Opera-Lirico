// The snapshot already expresses due dates in Rome. UTC is used only for
// Gregorian calendar arithmetic so a device in any time zone sees the same grid.
module.exports=function calendar(list,month,selected) {
  const count={}
  for (const row of list) if (row.due) count[row.due]=(count[row.due]||0)+1
  const months=Array.from(new Set(Object.keys(count).map(day=>day.slice(0,7)))).sort()
  if (!months.includes(month)) month=months[0]
  if (!month) return null
  const [year,m]=month.split('-').map(Number)
  const offset=(new Date(Date.UTC(year,m-1,1)).getUTCDay()+6)%7
  const last=new Date(Date.UTC(year,m,0)).getUTCDate()
  const dates=[]
  for(let day=1-offset;day<=last;day++) {
    const key=month+'-'+(day<10?'0':'')+day
    dates.push({key,day:day>0?day:'',count:count[key]||0})
  }
  const i=months.indexOf(month)
  const chosen=count[selected] && selected.slice(0,7)===month ? selected : ''
  return {month,chosen,title:year+' 年 '+m+' 月',prev:months[i-1]||'',next:months[i+1]||'',dates}
}
