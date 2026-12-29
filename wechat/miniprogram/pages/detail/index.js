const db = require('../../lib/catalog')
Page({
  data:{record:null,saved:false,status:'',links:[],edition:db.edition()},
  onLoad(options) {
    this.item=db.find(options.id)
    if (!this.item) return
    const {id,title,category,facts,note} = this.item
    this.setData({record:{id,title,category,facts,note}})
  },
  onShow() {
    this.refresh()
    this.timer=setInterval(()=>this.refresh(),60000)
  },
  onHide() { clearInterval(this.timer) },
  onUnload() { clearInterval(this.timer) },
  refresh() {
    if (!this.item) return
    const now=Date.now()
    const links=this.item.links.filter(link=>link.label!=='报名页面'||!db.expired(this.item,now))
    this.setData({links,status:db.status(this.item,now)})
    try { this.setData({saved:db.bookmarks().includes(this.item.id)}) }
    catch (_) { db.storageError() }
  },
  save() {
    try { db.toggle(this.item.id); this.refresh() }
    catch (_) { db.storageError() }
  },
  copy(e) {
    const link=this.data.links[e.currentTarget.dataset.index]
    if (!link || !/^https:\/\//.test(link.url)) return
    wx.setClipboardData({data:link.url,fail:()=>wx.showToast({title:'未能复制，请长按网址',icon:'none'})})
  },
  discover() { wx.switchTab({url:'/pages/discover/index'}) },
  onShareAppMessage() {
    return this.item ? {title:this.item.title,path:'/pages/detail/index?id='+this.item.id}
      : {title:'OperaLab',path:'/pages/discover/index'}
  }
})
