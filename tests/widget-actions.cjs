// Run with node tests/widget-actions.cjs. Simulate the action and normal render separately.
const assert=require("node:assert/strict")
const fs=require("node:fs")
const code=fs.readFileSync("scriptable/StockDashboard.js","utf8")
const fixture=JSON.parse(fs.readFileSync("dashboard.json"))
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
let phase=0,feed=fixture
const urls=[]
class Request{
  constructor(url){this.url=url}
  async loadJSON(){
    requests++
    urls.push(this.url)
    if(this.url.includes("dashboard.json"))return structuredClone(feed)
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
  // The screenshot case. A direct price-only cache exists before the
  // delayed report gets published. The button must replace it on the same day.
  const path="docs/stock-board-v1.json"
  const direct={day:fixture.day,at:fixture.at,idx:fixture.idx,direct:true,
    stocks:fixture.stocks.map(({t,close,chg,low,high,pct})=>({t,close,chg,low,high,pct}))}
  store.set(path,JSON.stringify(direct))
  feed=null
  await tap("refresh")
  assert(labels.includes("시세만 수신 · 시황 대기"))
  assert(labels.some(s=>s.includes("전일 종가")&&s.includes("뉴스 미수신")))
  assert(!labels.some(s=>s.includes("상세 시세 보기")))
  feed=fixture
  await tap("refresh")
  assert(labels.includes(fixture.mood.head))
  for(const s of fixture.stocks){
    assert(labels.includes("📌 "+s.short))
    assert(labels.some(x=>x.includes("풋/콜 "+s.pc.toFixed(2))))
  }
  assert.deepEqual(JSON.parse(store.get(path)).news,fixture.news)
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
