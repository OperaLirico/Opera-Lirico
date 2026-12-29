const data = require('../generated/catalog')
const key = 'operalab.local.bookmarks.v1'
const tabs = {
  discover: { title: '意大利声乐机会', art: 'teatro', hint: '搜城市、声部或导师', filters: ['全部','大师班','比赛','试镜','合唱团','演出'] },
  scores: { title: '声乐曲库', art: 'piano', hint: '搜曲名、作曲家或角色', filters: ['全部','咏叹调','整部歌剧','歌曲','本站 PDF'] },
  schools: { title: '院校与剧院', art: 'arena', hint: '搜城市、院校或剧院', filters: ['全部','音乐学院','歌剧学院','剧院'] },
  saved: { title: '我的收藏', hint: '在收藏中搜索', filters: ['全部','声乐机会','曲库','院校剧院'] }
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
  if (filter==='咏叹调') return /咏叹调|歌剧选段/.test(item.category)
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
    status:status(row,now), date:date.slice(5).replace('-','/'),year:date.slice(0,4),
    saved:saved.includes(row.id)
  }
}
function bookmarks() {
  const ids = wx.getStorageSync(key)
  if (!ids) return []
  if (!Array.isArray(ids)) throw Error('Invalid bookmark data')
  return ids.filter(id=>typeof id==='string')
}
function toggle(id) {
  if (!find(id)) return
  const ids=bookmarks()
  wx.setStorageSync(key, ids.includes(id) ? ids.filter(v=>v!==id) : [id].concat(ids))
}
function edition() {
  return '离线版 · '+data.built.replace(/-/g,'.')
}
function storageError() {
  wx.showToast({title:'无法使用本机存储，请检查空间',icon:'none'})
}
module.exports={tabs,find,expired,status,search,summary,bookmarks,toggle,edition,storageError}
