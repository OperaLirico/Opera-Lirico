const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const os=require('node:os')
const path=require('node:path')
const {after,before}=test
const root=fs.mkdtempSync(path.join(os.tmpdir(),'operalab-wechat-'))
let db,project,expiresAt,data,storage,notice,url,clipboard
before(async()=>{
  const api=await import('../scripts/build-wechat.mjs')
  project=api.project
  expiresAt=api.expiresAt
  fs.cpSync('wechat/miniprogram',root,{recursive:true,filter:f=>path.basename(f)!=='generated'})
  data=api.build(path.join(root,'generated'))
  db=require(root+'/lib/catalog.js')
  global.wx={
    getStorageSync:()=>storage, setStorageSync:(k,v)=>{storage=v},
    showToast:opts=>{notice=opts.title}, navigateTo:opts=>{url=opts.url},
    setClipboardData:opts=>{clipboard=opts.data}
  }
})
after(()=>{delete global.wx;delete global.Page;fs.rmSync(root,{recursive:true,force:true})})
function mount(route,opts={}) {
  let page
  global.Page=config=>{page=config}
  require(path.join(root,'pages',route,'index.js'))
  page.setData=patch=>Object.assign(page.data,patch)
  if(page.onLoad)page.onLoad(opts)
  page.refresh()
  return page
}
const tap=dataset=>({currentTarget:{dataset}})
const search=(tab,q,f='全部')=>db.search(tab,q,f,[],0)

test('offline project contains public facts only and has no network or authentication dependency',()=>{
  const config=require(root+'/app.json')
  assert.equal(config.pages.length,5)
  const files=fs.readdirSync(root,{recursive:true}).map(f=>path.join(root,f)).filter(f=>fs.statSync(f).isFile())
  assert.ok(files.reduce((n,f)=>n+fs.statSync(f).size,0)<2*1024*1024)
  for(const name of config.pages) for(const ext of ['.js','.wxml'])assert.ok(fs.existsSync(path.join(root,name+ext)))
  for(const file of files.filter(f=>f.endsWith('.js')||f.endsWith('.wxml'))) {
    assert.doesNotMatch(fs.readFileSync(file,'utf8'),/wx\.(request|login|getUserProfile|downloadFile|getClipboardData)|<web-view|AppSecret|access_token|page_text|sourceSha256|lyrics_original/)
  }
  assert.ok(data.items.length>0)
  for (const r of data.items) {
    assert.ok(r.links.length>0)
    for (const link of r.links)assert.match(link.url,/^https:\/\//)
    assert.ok(!r.title.includes('旧域名'))
  }
})
test('unpublished projections, obsolete records, duplicate URLs and credential URLs are excluded',()=>{
  const row={title:'公开简章',id:'a',group:'courses',category:'声乐大师班',facts:[],links:[
    ['公告','https://example.org'],['简章','https://example.org/'],['附件','https://me:password@example.org'],['更多','javascript:alert(1)']]}
  assert.equal(project(row).links.length,1)
  assert.equal(project({...row,archived:true}),null)
  assert.equal(project({...row,group:'candidates'}),null)
  assert.equal(project({...row,facts:[['报名状态','已截止']]}),null)
  assert.equal(project({...row,links:[['a','http://example.org']]}),null)
})
test('Rome date boundaries account for summer, winter and DST switch days',()=>{
  for(const [date,instant] of [['2027-01-15','2027-01-15T23:00Z'],['2027-06-02','2027-06-02T22:00Z'],['2027-03-28','2027-03-28T22:00Z'],['2027-10-31','2027-10-31T23:00Z'],['2027-04-04T18:00+02:00','2027-04-04T16:00Z']]) {
    const expires=expiresAt(date)
    assert.equal(expires,Date.parse(instant))
    assert.equal(db.expired({expires},expires-1),false)
    assert.equal(db.status({expires},expires),'已截止')
  }
})
test('ambiguous and month-only notices never acquire invented application deadlines',()=>{
  const r={title:'课程',id:'test',group:'courses',category:'声乐大师班',links:[['简章','https://example.org']]}
  const item=project({...r,facts:[['时间说明','2027年3月（日期待定）'],['报名状态','预告']]})
  assert.equal(item.status,'预告')
  assert.equal(item.due,'')
  assert.equal(item.expires,expiresAt('2027-03-31'))
  const conflict=project({...r,facts:[['报名截止','两份简章日期不一致']]})
  assert.equal(conflict.due,'')
  assert.equal(conflict.status,'核对简章')
})
test('bilingual names, diacritics and score sources resolve to the right edition',()=>{
  const row=search('scores','偷洒一滴泪','本站 PDF')[0]
  assert.equal(search('scores','Una furtiva lagrima')[0].id,row.id)
  assert.equal(search('scores','多尼采蒂 男高音').some(r=>r.id===row.id),true)
  assert.match(row.links[0].url,/una-furtiva-lagrima\.pdf$/)
  assert.ok(search('scores','La donna e mobile').length)
  assert.ok(search('scores','茶花女','整部歌剧').length)
  assert.ok(search('schools','米兰','剧院').some(r=>r.title==='Teatro alla Scala'))
  assert.ok(search('schools','Milano','音乐学院').length)
  assert.equal(search('scores','__proto__').length,0)
})
test('shared entry, detail copy and local-only bookmarks work across native page controllers',()=>{
  storage=[]
  const list=mount('scores')
  assert.equal(list.data.rows.length,15)
  list.next()
  assert.equal(list.data.rows.length,30)
  list.input({detail:{value:'偷洒一滴泪'}})
  const id=list.data.rows[0].id
  list.open(tap({id}))
  const page=mount('detail',{id})
  assert.equal(page.onShareAppMessage().path,url)
  page.copy(tap({index:0}))
  assert.equal(clipboard,db.find(id).links[0].url)
  page.save()
  const saved=mount('saved')
  assert.equal(saved.data.count,1)
  assert.deepEqual(storage,[id])
  saved.save(tap({id}))
  assert.equal(saved.data.count,0)
  list.reset()
  assert.equal(list.data.rows.length,15)
  storage='broken'
  list.save(tap({id}))
  assert.match(notice,/本机存储/)
  assert.equal(storage,'broken')
  storage=[]
})
test('saved past editions remain identifiable, missing links fall back safely',()=>{
  const row=data.items.find(r=>r.due)
  if(row) {
    assert.ok(!db.search('discover','','全部',[],row.expires).some(x=>x.id===row.id))
    assert.equal(db.search('saved','','全部',[row.id],row.expires)[0].id,row.id)
  }
  assert.equal(db.find('../outside'),undefined)
  assert.equal(db.find('__proto__'),undefined)
})
test('calendar uses Monday columns, real cutoffs and local calendar days even across years',()=>{
  const calendar=require(root+'/lib/calendar')
  const rows=[{due:'2027-12-29'},{due:'2028-02-29'},{due:'2028-02-29'},{due:'',status:'预告'}]
  const dec=calendar(rows)
  assert.equal(dec.month,'2027-12')
  assert.equal(dec.next,'2028-02')
  const feb=calendar(rows,dec.next,'2028-02-29')
  assert.equal(feb.prev,dec.month)
  assert.equal(feb.dates[1].day,1)
  assert.equal(feb.dates.at(-1).count,2)
  assert.equal(feb.chosen,'2028-02-29')
  assert.equal(calendar(rows,'2028-02','2028-02-28').chosen,'')
  assert.equal(calendar([{due:'',status:'预告'}]),null)
})
test('date selection displays the advertised course separately and follows search filters',()=>{
  const row=project({title:'课堂',group:'courses',category:'声乐大师班',id:'example',
    facts:[['课程日期','2028-02-28 至 2028-03-02']],deadline:'2028-01-21',
    links:[['简章','https://example.org']]})
  assert.equal(row.session,'课程日期 2028年2月28日—3月2日')
  assert.equal(row.due,'2028-01-21')
  const list=mount('discover')
  list.toggleCalendar()
  const day=list.data.grid?.dates.find(d=>d.count)
  if (day) {
    list.chooseDay(tap({day:day.key}))
    assert.equal(list.data.count,day.count)
    assert.ok(list.data.rows.every(r=>db.find(r.id).due===day.key))
  }
  list.input({detail:{value:'no_such_program'}})
  assert.equal(list.data.grid,null)
  assert.equal(list.data.count,0)
  list.reset()
  assert.equal(list.data.calendar,false)
  list.start({touches:[{clientX:240,clientY:100}]})
  list.end({changedTouches:[{clientX:95,clientY:102}]})
  assert.equal(list.data.slide,1)
  assert.equal(list.data.paused,true)
  list.visit(tap({tab:'schools',filter:'音乐学院',query:'米兰 & Milano'}))
  const target=new URL(url,'https://example.org')
  assert.equal(target.pathname,'/pages/schools/index')
  assert.equal(target.searchParams.get('q'),'米兰 & Milano')
  assert.equal(target.searchParams.get('filter'),'音乐学院')
  list.visit(tap({tab:'../outside'}))
  assert.equal(url,target.pathname+target.search)
})
test('bookmark upgrades keep old IDs, restrict progress and confirm removal',()=>{
  const row=data.items.find(r=>r.tab==='discover')
  const score=data.items.find(r=>r.tab==='scores')
  if(!row||!score)return
  storage=[row.id,score.id]
  db.setStage(score.id,'已提交')
  db.setStage(row.id,'非法状态')
  assert.deepEqual(storage,[row.id,score.id])
  db.setStage(row.id,'准备中')
  assert.equal(db.readPlan().progress[row.id],'准备中')
  assert.deepEqual(db.bookmarks(),[row.id,score.id])
  let called=0
  wx.showModal=opts=>opts.success({confirm:false})
  db.changeBookmark(row.id,()=>called++)
  assert.equal(called,0)
  assert.equal(db.readPlan().progress[row.id],'准备中')
  wx.showModal=opts=>opts.success({confirm:true})
  db.changeBookmark(row.id,()=>called++)
  assert.equal(called,1)
  assert.deepEqual(storage,[score.id])
  delete wx.showModal
  storage=[]
})
