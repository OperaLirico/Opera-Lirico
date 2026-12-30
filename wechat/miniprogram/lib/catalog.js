const data = require('../generated/catalog')
const key = 'operalab.local.bookmarks.v1'
const stages=['已收藏','准备中','已提交','已结束']
const tabs = {
  discover: { title:'意大利声乐机会', hint:'搜索试镜、声部、城市或院校', filters:['全部','大师班','比赛','合唱团','培训','试镜','演出'] },
  scores: { title:'声乐曲目库', subtitle:'Vocal Repertoire', hint:'曲名、作曲家或角色', filters:['全部','歌曲','咏叹调与选段','整部歌剧'] },
  schools: { title:'院校与剧院', subtitle:'Conservatori e Teatri', hint:'城市、院校或剧院', filters:['全部','音乐学院','歌剧学院','剧院'] },
  saved: { title:'申请清单', subtitle:'Le mie candidature', hint:'在清单中搜索', filters:['全部','声乐机会','曲库','院校剧院'] }
}

function normalize(value) {
  const lower = String(value).toLowerCase()
  const plain = lower.normalize ? lower.normalize('NFD') : lower
  return plain.replace(/[\u0300-\u036f'’·]/g,'').trim()
}
const index = data.items.map(item => ({ item, text:normalize(item.keywords) }))
const find = id => data.items.find(x => x.id===id)
const expired = (record, now) => !!record.expires && now >= record.expires
function status(item, now) {
  return expired(item,now) ? '已截止' : item.status || ''
}

function matches(item, filter) {
  if (filter==='全部') return true
  if (filter==='本站 PDF') return item.pdf===filter
  if (filter==='咏叹调与选段' || filter==='咏叹调') return /咏叹调|歌剧选段/.test(item.category)
  if (filter==='歌曲') return item.category.includes('歌曲')
  const savedFilter = {'声乐机会':'discover','曲库':'scores','院校剧院':'schools'}
  return savedFilter[filter] ? item.tab===savedFilter[filter] : item.category===filter
}
function search(tab, query, filter, saved, now) {
  const terms = normalize(query).replace(/试唱/g,'试镜').replace(/\bmezzo[ -]soprano\b/g,'mezzosoprano')
    .replace(/(大师班|女高音|女中音|女低音|假声男高音|男高音|男中音|男低音|比赛|试镜|合唱团|院校|音乐学院|歌剧学院|剧院)/g,' $1 ')
    .split(/\s+/).filter(Boolean).map(s=>Object.prototype.hasOwnProperty.call(data.synonyms,s)?data.synonyms[s]:s)
  const rows = index.filter(({item,text}) => {
    if (tab==='saved' ? !saved.includes(item.id) : item.tab!==tab || expired(item,now)) return false
    return matches(item,filter) && terms.every(t=>text.includes(t))
  }).map(entry=>entry.item)
  if (tab==='discover') rows.sort((a,b)=>(a.due?a.expires:Infinity)-(b.due?b.expires:Infinity))
  if (tab==='saved') rows.sort((a,b)=>saved.indexOf(a.id)-saved.indexOf(b.id))
  return rows
}
function summary(row,saved,now) {
  const date = row.due || ''
  return {
    id:row.id, title:row.title, category:row.category, byline:row.byline,
    session:row.session||'', city:row.city||'', pdf:row.pdf||'',
    status:status(row,now), day:date.slice(8),month:date.slice(5,7),year:date.slice(0,4),
    saved:saved.includes(row.id)
  }
}
// Keep legacy string IDs. Only entries with progress need an object.
function readPlan() {
  const values=wx.getStorageSync(key) || []
  if (!Array.isArray(values)) throw Error('Invalid bookmark data')
  const ids=[], progress={}
  for (const value of values) {
    const id=typeof value==='string'?value:value && value.id
    if (typeof id!=='string' || !/^[a-z0-9-]+$/.test(id) || ids.includes(id)) continue
    ids.push(id)
    progress[id]=stages.includes(value.stage)?value.stage:stages[0]
  }
  return {ids,progress}
}
function bookmarks() { return readPlan().ids }
function writePlan({ids,progress}) {
  wx.setStorageSync(key,ids.map(id=>progress[id] && progress[id]!==stages[0]?{id,stage:progress[id]}:id))
}
function changeBookmark(id,done) {
  if (!find(id)) return
  const change=()=>{
    try {
      const plan=readPlan()
      if (plan.ids.includes(id)) plan.ids=plan.ids.filter(x=>x!==id)
      else plan.ids.unshift(id)
      writePlan(plan)
      done()
    } catch (_) { storageError() }
  }
  try {
    const current=readPlan().progress[id]
    if (current && current!==stages[0]) {
      wx.showModal({title:'移出申请清单？',content:'这条记录的申请进度也会删除。',confirmText:'移出',
        success:r=>{if(r.confirm) change()}})
    } else change()
  } catch (_) { storageError() }
}
function setStage(id,stage) {
  const plan=readPlan()
  if (!stages.includes(stage) || !plan.ids.includes(id) || !find(id) || find(id).tab!=='discover') return
  plan.progress[id]=stage
  writePlan(plan)
}
function edition() {
  return '离线版 · '+data.built.replace(/-/g,'.')
}
function storageError() {
  wx.showToast({title:'无法使用本机存储，请检查空间',icon:'none'})
}
module.exports={tabs,find,expired,status,search,summary,bookmarks,readPlan,changeBookmark,stages,setStage,edition,storageError}
