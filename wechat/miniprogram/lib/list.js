const db = require('./catalog')
const calendar = require('./calendar')
const batch = 15
const links = [
  {label:'首页',tab:'discover'}, {label:'招募与比赛',tab:'discover',board:true},
  {label:'音乐学院',tab:'schools',filter:'音乐学院'}, {label:'歌剧院培训',tab:'schools',filter:'歌剧学院'},
  {label:'大师班',tab:'discover',filter:'大师班'}, {label:'曲目资料',tab:'scores'},
  {label:'歌剧院',tab:'schools',filter:'剧院'}, {label:'申请清单',tab:'saved'}
]
const scenes=['teatro','piano','arena']
function decode(value) {
  try { return decodeURIComponent(value||'') }
  catch (_) { return '' }
}
function summary(tab) {
  if (tab==='scores') {
    const scores=db.search(tab,'','全部',[],0)
    return ['本站 PDF','馆藏 PDF'].map(label=>label+' '+scores.filter(x=>x.pdf===label).length+' 份').join(' · ')
  }
  if (tab==='schools') return '音乐学院、歌剧学院与剧院的招生资料和官网'
  return '收藏的项目和申请进度只保存在这台设备上'
}
module.exports = function list(tab) {
  const config=db.tabs[tab], home=tab==='discover'
  return {
    data:{
      tab,home,title:config.title,subtitle:config.subtitle||'',hint:config.hint,filters:config.filters,
      edition:db.edition(),intro:home?'':summary(tab),filter:'全部',query:'',rows:[],count:0,more:false,
      menu:false,links,scenes,slide:0,paused:false,full:false,filtered:false,schools:0,local:false,
      calendar:false,grid:null,week:['一','二','三','四','五','六','日']
    },
    onLoad(options) {
      const requested=decode(options.filter)
      const filter=config.filters.includes(requested) && requested!=='培训'?requested:'全部'
      const query=decode(options.q).slice(0,64)
      this.setData({filter,query})
      this.jump=home && options.board==='1'
    },
    onReady() { if (this.jump) this.submit() },
    onShow() {
      this.stop()
      this.refresh()
      this.timer=setInterval(()=>this.refresh(),60000)
      if (home) this.rotation=setInterval(()=>{
        if (!this.data.paused && !this.data.menu && !this.focused) this.move(1)
      },7000)
    },
    stop() { clearInterval(this.timer); clearInterval(this.rotation); this.focused=false },
    onHide() { this.stop() },
    onUnload() { this.stop() },
    move(delta) { this.setData({slide:(this.data.slide+delta+scenes.length)%scenes.length}) },
    pause() { this.setData({paused:!this.data.paused}) },
    slideTo(e) { this.setData({slide:Number(e.currentTarget.dataset.index),paused:true}) },
    start(e) { this.touch=e.touches[0] },
    end(e) {
      const a=this.touch,b=e.changedTouches[0]
      this.touch=null
      if (a && b && Math.abs(a.clientX-b.clientX)>Math.max(40,Math.abs(a.clientY-b.clientY))) {
        this.move(a.clientX>b.clientX?1:-1)
        this.setData({paused:true})
      }
    },
    focus() { this.focused=true },
    blur() { this.focused=false },
    toggleMenu() { this.setData({menu:!this.data.menu}) },
    visit(e) {
      const {tab:dest,filter,board,query}=e.currentTarget.dataset
      if (!Object.prototype.hasOwnProperty.call(db.tabs,dest)) return
      this.setData({menu:false})
      if (dest===tab) {
        this.reset()
        if (filter) this.select(e)
        if (board || filter) this.submit()
        else wx.pageScrollTo({scrollTop:0,duration:200})
        return
      }
      const url='/pages/'+dest+'/index?filter='+encodeURIComponent(filter||'全部')+
        '&board='+(board || filter?'1':'0')+'&q='+encodeURIComponent(query||'')
      if (home) wx.navigateTo({url})
      else if (dest==='discover') wx.reLaunch({url})
      else wx.redirectTo({url})
    },
    discover() {
      if (!home && getCurrentPages().length>1) wx.navigateBack({delta:1})
      else wx.reLaunch({url:'/pages/discover/index'})
    },
    refresh() {
      try { this.plan=db.readPlan() }
      catch (_) { this.plan={ids:[],progress:{}}; db.storageError() }
      this.update(this.limit||batch)
    },
    update(limit) {
      this.limit=limit
      const now=Date.now(), {ids,progress}=this.plan
      const {filter,query,full,local,calendar:showCalendar}=this.data
      const filtered=!!query || filter!=='全部' || local
      let list=db.search(tab,query,filter,ids,now)
      const changes={filtered}
      if (home) {
        const all=filtered?db.search(tab,'','全部',ids,now):list
        const preview=all.filter(x=>x.status==='预告').length
        changes.intro=(all.length-preview)+' 项声乐机会，'+preview+' 项活动预告'
        changes.schools=query ? db.search('schools',query,'全部',ids,now).length : 0
        const grid=showCalendar?calendar(list,this.month,this.chosen):null
        changes.grid=grid
        if (grid) {
          this.month=grid.month
          this.chosen=grid.chosen
          list=list.filter(r=>grid.chosen?r.due===grid.chosen:r.due.startsWith(grid.month))
        }
        if (!filtered && !full && !showCalendar) limit=5
      }
      if (local) list=list.filter(r=>r.pdf==='本站 PDF')
      const rows=list.slice(0,limit).map(r=>{
        const item=db.summary(r,ids,now)
        if (tab==='saved' && r.tab==='discover') item.stage=progress[r.id]
        return item
      })
      this.setData(Object.assign(changes,{rows,count:list.length,more:list.length>limit}))
    },
    apply(patch) {
      this.month=this.chosen=''
      this.setData(patch)
      this.update(batch)
    },
    input(e) { this.apply({query:e.detail.value}) },
    submit() { wx.pageScrollTo({selector:home?'.board':'.count',offsetTop:-80,duration:220}) },
    reset() { this.apply({query:'',filter:'全部',full:false,calendar:false,local:false}) },
    select(e) {
      const filter=e.currentTarget.dataset.filter
      if (filter==='培训') {
        this.visit({currentTarget:{dataset:{tab:'schools',filter:'歌剧学院',query:this.data.query}}})
      } else if (config.filters.includes(filter)) this.apply({filter})
    },
    toggleLocal() { this.apply({local:!this.data.local}) },
    expand() { this.apply({full:this.data.calendar || !this.data.full,calendar:false}) },
    toggleCalendar() { this.apply({calendar:!this.data.calendar}) },
    changeMonth(e) {
      const month=e.currentTarget.dataset.month
      if (!month) return
      this.month=month
      this.chosen=''
      this.update(batch)
    },
    chooseDay(e) {
      const day=e.currentTarget.dataset.day
      this.chosen=day===this.chosen?'':day
      this.update(batch)
    },
    next() {
      if (!this.data.more) return
      this.setData({full:true})
      this.update(this.limit+batch)
    },
    open(e) {
      const id=e.currentTarget.dataset.id
      if (db.find(id)) wx.navigateTo({url:'/pages/detail/index?id='+id})
    },
    save(e) { db.changeBookmark(e.currentTarget.dataset.id,()=>this.refresh()) },
    stage(e) {
      const id=e.currentTarget.dataset.id
      wx.showActionSheet({itemList:db.stages,success:result=>{
        try { db.setStage(id,db.stages[result.tapIndex]); this.refresh() }
        catch (_) { db.storageError() }
      }})
    }
  }
}
