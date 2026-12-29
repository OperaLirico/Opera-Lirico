const db = require('./catalog')
const batch = 15
module.exports = function list(tab) {
  const config = db.tabs[tab]
  return {
    data: {
      tab, title:config.title, art:config.art||'', hint:config.hint, filters:config.filters,
      edition:db.edition(), filter:'全部', query:'', rows:[], count:0, more:false
    },
    onShow() {
      this.refresh()
      this.timer=setInterval(()=>this.refresh(),60000)
    },
    onHide() { clearInterval(this.timer) },
    onUnload() { clearInterval(this.timer) },
    refresh() {
      try { this.saved=db.bookmarks() }
      catch (_) { this.saved=[]; db.storageError() }
      this.update(this.limit || batch)
    },
    update(limit) {
      this.limit=limit
      const now=Date.now()
      const list=db.search(tab,this.data.query,this.data.filter,this.saved,now)
      const rows=list.slice(0,limit).map(r=>db.summary(r,this.saved,now))
      this.setData({rows,count:list.length,more:list.length>limit})
    },
    input(e) { this.setData({query:e.detail.value}); this.update(batch) },
    reset() { this.setData({query:'',filter:'全部'}); this.update(batch) },
    select(e) { this.setData({filter:e.currentTarget.dataset.filter}); this.update(batch) },
    next() { if (this.data.more) this.update(this.limit+batch) },
    open(e) {
      const id=e.currentTarget.dataset.id
      if (db.find(id)) wx.navigateTo({url:'/pages/detail/index?id='+id})
    },
    save(e) {
      try { db.toggle(e.currentTarget.dataset.id); this.refresh() }
      catch (_) { db.storageError() }
    },
    discover() { wx.switchTab({url:'/pages/discover/index'}) }
  }
}
