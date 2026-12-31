// Run with node tests/widget-actions.cjs. Simulate the action and normal render separately.
const assert=require("node:assert/strict")
const fs=require("node:fs")
const code=fs.readFileSync("scriptable/StockDashboard.js","utf8")
const fixture=JSON.parse(fs.readFileSync("dashboard.last-good.json"))
const store=new Map()
const fm={documentsDirectory:()=>"docs",joinPath:(a,b)=>a+"/"+b,
  readString:key=>store.get(key),writeString:(key,value)=>store.set(key,value)}
let layout='',buttons,links,labels,rendered,requests=0
class Stack{
  addStack(){const child=new Stack();child.parent=this;return child}
  setPadding(){}
  addDate(date){
    // Scriptable timer style displays m:ss or h:mm:ss since the reference date.
    return {applyTimerStyle(){
      const elapsed=Math.floor((Date.now()-date.getTime())/1000)
      const h=Math.floor(elapsed/3600),m=Math.floor(elapsed/60)%60
      labels.push((h?h+":"+String(m).padStart(2,"0"):String(m))+":"+String(elapsed%60).padStart(2,"0"))
    }}
  }
  addText(text){labels.push(text);return {}}
  addButton(title,{id}){
    assert.equal(title,id==="refresh"?"↻":id==="home"?"‹":"›")
    if(layout==="native")assert.equal(this.size,undefined)
    else {
      assert.equal(this.size.width,0)
      assert.equal(this.size.height,30)
      assert.equal(this.cornerRadius,undefined)
    }
    assert(id&&!buttons.has(id))
    buttons.set(id,title)
  }
  set url(value){links.push(value);this.link=value}
  get url(){return this.link}
  layoutVertically(){} layoutHorizontally(){} centerAlignContent(){} addSpacer(){}
}
let phase=0,feed=fixture,spare=null,closingDay=null
const urls=[]
class Request{
  constructor(url){this.url=url}
  async loadJSON(){
    requests++
    urls.push(this.url)
    if(this.url.includes("dashboard.last-good.json")){
      assert.equal(this.headers.Accept,"application/vnd.github.raw+json")
      return structuredClone(spare)
    }
    if(this.url.includes("dashboard.json"))return structuredClone(feed)
    if(closingDay&&this.url.includes("interval=1d")){
      const ts=Date.parse(closingDay+"T21:00:00Z")/1000
      return {chart:{result:[{timestamp:[ts-86400,ts],indicators:{quote:[
        {close:[100,120],low:[95,110],high:[110,130]}]}}]}}
    }
    if(phase===3){
      if(this.url.includes("coinbase.com"))return {open:"47000.00",last:"47470.00"}
      if(this.url.includes("api.stock.naver.com")){
        const id=this.url.includes(".IXIC")?".IXIC":".INX"
        return [{worldIndexSymbol:id,localTradedAt:new Date().toISOString(),
          closePrice:id===".IXIC"?"25,100.21":"7,205.10",fluctuationsRatio:"0.82"}]
      }
      return null
    }
    if(phase===2)return null
    if(this.url.includes("open-meteo"))return {current:{temperature_2m:7+phase,weather_code:0}}
    if(this.url.includes("coingecko"))return {bitcoin:{usd:48000+phase,usd_24h_change:1}}
    if(this.url.includes("interval=1m")){
      const base=this.url.includes("IXIC")?24000:7000
      return {chart:{result:[{meta:{regularMarketPrice:base+phase,chartPreviousClose:base,regularMarketTime:Date.now()/1000}}]}}
    }
    return null
  }
}
const api={FileManager:{local:()=>fm},ListWidget:Stack,Request,Size:class{constructor(width,height){Object.assign(this,{width,height})}},Color:class{},
  Font:{boldSystemFont(){},systemFont(){}},LinearGradient:class{},
  Script:{name:()=>"StockDashboard",complete(){},setWidget(){rendered=true}}}
const execute=new (async()=>{}).constructor("args","config",...Object.keys(api),code)
async function render(id){
  rendered=false;buttons=new Map();links=[];labels=[]
  await execute({widgetParameter:layout,widgetAction:id?{id}:null,queryParameters:{}},{runsInWidget:!id,widgetFamily:"extraLargePortrait"},...Object.values(api))
  assert.equal(rendered,!id)
  assert(!links.some(u=>u.startsWith("scriptable:")))
}
async function tap(id){
  assert(buttons.has(id))
  const before=requests
  await render(id)
  await render()
  if(id!=="refresh")assert.equal(requests,before)
  else assert(requests>before)
}
;(async()=>{
  await render()
  for(const stock of fixture.stocks){
    assert(stock.short && stock.short!=="관련 뉴스 보기")
    assert(labels.includes("📌 "+stock.short))
  }
  for(const id of ["market","econ","GOOGL","AMZN","NVDA","SPCX"]){
    await tap(id)
    assert(buttons.has("home"))
    assert(labels.includes(id==="market"?"시장 시황":id==="econ"?"경제지표":id))
    if(id==="market")assert(labels.includes("▲ 상승 요인"))
    if(id==="econ")assert(fixture.econ.every(e=>labels.includes(e.name)))
    if(id.length>=4&&id===id.toUpperCase()){
      const news=fixture.news.filter(n=>n.t===id).slice(0,5)
      assert(news.every(n=>labels.includes(n.title)))
      const detail=fixture.stocks.find(s=>s.t===id).why
      assert(detail && labels.includes("📌 "+detail))
      assert(news.every(n=>!detail.includes(n.title)))
      assert.deepEqual(links,news.map(n=>n.url).filter(u=>/^https:\/\//.test(u)))
    }
    await tap("home")
    assert(buttons.has("market"))
  }
  for(const id of ["market","econ","GOOGL","AMZN","NVDA","SPCX"])assert.equal(buttons.get(id),"›")
  phase=1
  urls.length=0
  await tap("refresh")
  assert.equal(urls.length,5)
  assert.equal(urls.filter(u=>u.includes("dashboard.json?refresh=")).length,1)
  assert(!urls.some(u=>u.includes("interval=1d")))
  assert.equal(urls.filter(u=>u.includes("interval=1m")).length,2)
  for(const v of ["7,001.00","24,001.00","$48,001","8°"])assert(labels.some(x=>x.includes(v)),v)
  assert.deepEqual(JSON.parse(store.get("docs/stock-board-v1.json")).idx,fixture.idx)
  // Replace a same-session partial feed even if every stock already has text.
  const cached=structuredClone(fixture)
  cached.at=new Date(Date.parse(fixture.at)-60000).toISOString()
  cached.stocks.forEach((stock,i)=>{
    stock.whyKind=i%2?"context":"unconfirmed"
    stock.short=i%2?"관련 소식 · 이전 기사":"마감 원인 미확인"
    stock.why="이전 기사의 요약"
  })
  store.delete("docs/stock-board-v1.json.good")
  store.set("docs/stock-board-v1.json",JSON.stringify(cached))
  await tap("refresh")
  for(const stock of fixture.stocks){
    assert(labels.includes("📌 "+stock.short))
    await tap(stock.t)
    assert(labels.includes("📌 "+stock.why))
    assert(!labels.includes("📌 이전 기사의 요약"))
    assert.equal(links.length,5)
    await tap("home")
  }
  console.log("Passed: a corrected feed replaces all four cached summaries and details")
  // A new partial from the same session may lose the text and its attribution.
  const partial=structuredClone(fixture)
  partial.at=new Date(Date.parse(fixture.at)+60000).toISOString()
  for(const s of partial.stocks)Object.assign(s,{short:"",why:"",whyKind:"unconfirmed",whySources:[]})
  feed=partial
  await tap("refresh")
  const recovered=JSON.parse(store.get("docs/stock-board-v1.json"))
  for(const [i,stock] of fixture.stocks.entries()){
    assert(labels.includes("📌 "+stock.short))
    assert.deepEqual(recovered.stocks[i].whySources,stock.whySources)
    assert.equal(recovered.stocks[i].whyKind,stock.whyKind)
  }
  feed=fixture
  // The screenshot case. A direct price-only cache exists before the
  // delayed report gets published. The button must replace it on the same day.
  const path="docs/stock-board-v1.json"
  const direct={day:fixture.day,at:fixture.at,idx:fixture.idx,direct:true,
    stocks:fixture.stocks.map(({t,close,chg,low,high,pct})=>({t,close,chg,low,high,pct}))}
  store.set(path,JSON.stringify(direct))
  feed=null
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  assert(labels.some(x=>x.includes("저장본")))
  // A first install with no prior full snapshot can still show verified prices.
  store.delete(path+".good")
  store.set(path,JSON.stringify(direct))
  await tap("refresh")
  assert(labels.includes("시세만 수신 · 시황 대기"))
  assert(!labels.some(s=>s.includes("마감 원인 미확인")||s.startsWith("📌")))
  assert(!labels.some(s=>s.includes("전일 종가")))
  assert(!labels.some(s=>s.includes("상세 시세 보기")))
  feed=fixture
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  for(const s of fixture.stocks){
    assert(labels.includes("📌 "+s.short))
    assert(labels.some(x=>x.includes("풋/콜 "+s.pc.toFixed(2))))
  }
  assert.deepEqual(JSON.parse(store.get(path)).news,fixture.news)
  // Price-only recaps used to look complete even with a newer correction available.
  const legacy=structuredClone(fixture)
  const spcx=legacy.stocks.find(s=>s.t==="SPCX")
  spcx.short="전일 대비 0.15% 상승"
  spcx.why="전일보다 0.15% 올라 155.15달러로 마감했다. 종가는 장중 저가에서 0.25달러 떨어진 수준이었다."
  store.delete(path+".good")
  store.set(path,JSON.stringify(legacy))
  await tap("SPCX")
  assert(!labels.some(x=>x.includes("마감 원인 미확인")||x.startsWith("📌")))
  assert(!labels.some(x=>x.includes("전일보다")))
  await tap("home")
  await tap("refresh")
  await tap("SPCX")
  assert(labels.includes("📌 "+fixture.stocks.find(s=>s.t==="SPCX").why))
  await tap("home")
  // A stale response or a network outage cannot roll back a full report.
  feed={...fixture,day:"2025-01-02",mood:{head:"과거 기사"}}
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  feed=null
  phase=2
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  assert.deepEqual(JSON.parse(store.get(path)).news,fixture.news)
  console.log("Passed: refresh restores same-session report, avoids stale or unavailable feeds")
  assert(labels.includes("7,001.00")&&labels.some(x=>x.includes("S&P ⚠")))
  assert(labels.some(x=>x.includes("BTC ⚠"))&&labels.some(x=>x.includes("⚠ 8°")))
  assert(buttons.has("econ"))
  // No usable main file, no network. The protected snapshot still renders.
  store.set(path,"{bad")
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  assert(labels.some(s=>s.includes("저장본")))
  await tap("NVDA")
  assert.equal(links.length,5)
  await tap("home")
  // First install with a malformed primary feed and a healthy backup endpoint.
  store.delete(path)
  store.delete(path+".good")
  spare=fixture
  feed={...fixture,econ:[null]}
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  assert(urls.some(s=>s.includes("dashboard.last-good.json")))
  // A later normal render restores the primary and repopulates the local backup.
  feed=fixture
  spare=null
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  assert(!labels.some(s=>s.includes("저장본")))
  assert.equal(JSON.parse(store.get(path+".good")).day,fixture.day)
  const originalClock=Date.now
  try{
    const next=Date.parse(fixture.day)+86400000
    closingDay=new Date(next).toISOString().slice(0,10)
    Date.now=()=>next+22*3600000
    feed=null
    await render()
    assert(labels.includes(fixture.mood.head))
    assert(labels.some(x=>x.includes("저장본")))
    assert.equal(JSON.parse(store.get(path)).day,fixture.day)
    assert(!labels.includes("$120.00"))
  }finally{Date.now=originalClock;closingDay=null}
  console.log("Passed: local and remote backup, corrupt primary, later prices never mix with older news")
  phase=3
  await tap("refresh")
  assert(labels.includes("$47,470")&&labels.some(x=>x.includes("1.00%")))
  assert(labels.includes("25,100.21")&&labels.includes("7,205.10"))
  assert(labels.some(x=>x.includes("나스닥 ⚠")))
  console.log("Passed: alternative index and BTC feeds")
  phase=2
  layout="native"
  await render()
  await tap("market")
  await tap("home")
  await tap("refresh")
  const realNow=Date.now
  try{
    for(const time of ["23:59:59","00:00:00","00:09:59","00:10:00","00:28:06","00:59:59","01:00:00","09:59:59","10:00:00"]){
      Date.now=()=>Date.parse("2026-12-20T"+time+"+09:00")
      await render()
      assert(labels.join("").startsWith(time),labels.slice(0,3).join(""))
    }
  }finally{Date.now=realNow}
  console.log("Passed: Seoul clock at midnight, 00:10, 00:28:06, 01:00 and 10:00")
  console.log("Passed: six pages, article links, back, refresh")
})()
