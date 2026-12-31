// Scriptable · 주식 대시보드
const FEED = "https://raw.githubusercontent.com/shk7jsa/stock-widget-data/main/dashboard.json"
const BACKUP = "https://api.github.com/repos/shk7jsa/stock-widget-data/contents/dashboard.last-good.json?ref=main"
const tickers = ["GOOGL","AMZN","NVDA","SPCX"]
const symbols = ["^GSPC","^IXIC",...tickers]
const now = Date.now(), fm = FileManager.local()
const path = fm.joinPath(fm.documentsDirectory(),"stock-board-v1.json")
const valid = Number.isFinite
const fmt = (x,n=2)=>valid(x)?x.toLocaleString("en-US",{minimumFractionDigits:n,maximumFractionDigits:n}):"–"
const signed = x=>valid(x)?(x>0?"+":"")+fmt(x):"–"
const pct = x=>valid(x)?signed(x)+"%":"–"
const white="#F2F2F4", gray="#ACAEB8", yellow="#FFD60A"
const tone=x=>x>0?"#FF6259":x<0?"#5AA9FF":gray
const pc=x=>valid(x)?fmt(x)+" "+(x<.7?"콜 우세":x>1?"풋 우세":"중립"):"미수신"
const seoul=new Date(now+9*3600000).toISOString()
const ny=new Intl.DateTimeFormat("en-US",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",hourCycle:"h23"})
function eastern(ms){
  const p={}
  ny.formatToParts(new Date(ms)).forEach(a=>p[a.type]=a.value)
  return {day:p.year+"-"+p.month+"-"+p.day,hour:Number(p.hour)}
}
const today=eastern(now)
async function json(url){
  try{
    const r=new Request(url)
    r.timeoutInterval=action==="refresh"?3:config.runsInWidget?4:7
    r.headers={"Cache-Control":manual?"no-cache":"max-age=60","User-Agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"}
    if(url===BACKUP){
      r.headers={...r.headers,Accept:"application/vnd.github.raw+json"}
      r.timeoutInterval=2
    }
    return await r.loadJSON()
  }catch(e){return null}
}
async function fillEconomy(d){
  if(!d.day||d.econ?.some(e=>e.act&&e.act!=="–"))return
  const series=[["Nonfarm Payrolls", "비농업 고용", "Non-Farm Employment Change"], ["Unemployment Rate", "실업률", "Unemployment Rate"], ["Core CPI", "근원 CPI 전월비", "Core CPI m/m"], ["CPI", "CPI 전월비", "CPI m/m"], ["Core PCE Price Index", "근원 PCE 전월비", "Core PCE Price Index m/m"], ["GDP", "GDP 성장률", "GDP q/q"], ["Fed Interest Rate Decision", "기준금리", "Federal Funds Rate"], ["PPI", "PPI 전월비", "PPI m/m"], ["Retail Sales", "소매판매 전월비", "Retail Sales m/m"], ["ISM Manufacturing PMI", "ISM 제조업", "ISM Manufacturing PMI"], ["ISM Non-Manufacturing PMI", "ISM 서비스업", "ISM Services PMI"], ["Initial Jobless Claims", "신규 실업수당", "Unemployment Claims"], ["Michigan Consumer Sentiment", "미시간 소비심리", "UoM Consumer Sentiment"], ["Michigan 1-Year Inflation Expectations", "미시간 1년 기대물가", "UoM Inflation Expectations"], ["Michigan 5-Year Inflation Expectations", "미시간 5년 기대물가", "UoM Inflation Expectations"], ["US Leading Index", "경기선행지수", "CB Leading Index m/m"], ["Current Account", "경상수지", "Current Account"], ["Philadelphia Fed Manufacturing Index", "필라델피아 연은", "Philly Fed Manufacturing Index"], ["Building Permits", "건축허가", "Building Permits"], ["Housing Starts", "주택착공", "Housing Starts"], ["CB Consumer Confidence", "소비자신뢰", "CB Consumer Confidence"], ["Durable Goods Orders", "내구재 주문", "Durable Goods Orders m/m"], ["JOLTs Job Openings", "구인 건수", "JOLTS Job Openings"], ["ADP Nonfarm Employment Change", "ADP 민간고용", "ADP Non-Farm Employment Change"], ["Industrial Production", "산업생산", "Industrial Production m/m"], ["Existing Home Sales", "기존주택판매", "Existing Home Sales"], ["New Home Sales", "신규주택판매", "New Home Sales"], ["Trade Balance", "무역수지", "Trade Balance"], ["Crude Oil Inventories", "원유 재고", "Crude Oil Inventories"]]
  const next=new Date(Date.parse(d.day)+86400000).toISOString().slice(0,10)
  const base="https://api.nasdaq.com/api/calendar/economicevents?date="
  const [a,b,week]=await Promise.all([json(base+d.day),json(base+next),json("https://nfs.faireconomy.media/ff_calendar_thisweek.json")])
  const titles=(Array.isArray(week)?week:[]).filter(e=>e.country==="USD"&&valid(Date.parse(e.date))&&eastern(Date.parse(e.date)).day===d.day).map(e=>e.title.toLowerCase())
  const due=series.filter(([en,label,alias])=>d.econ?.some(e=>e.name===label)||titles.some(t=>t.endsWith(alias.toLowerCase())))
  const pages=[a,b].map(p=>(p?.data?.rows||[]).filter(x=>x.country==="United States"&&String(x.actual||"").trim()))
  const scores=pages.map(page=>due.filter(([en])=>page.some(r=>r.eventName===en)).length)
  if(scores[0]===scores[1])return
  const page=pages[scores[0]>scores[1]?0:1]
  const val=x=>String(x??"").trim()||"–"
  const num=x=>{
    const m=x.replace(/,/g,"").match(/^([+-]?[0-9.]+)([KMBT%]?)$/)
    return m?Number(m[1])*({K:1e3,M:1e6,B:1e9,T:1e12}[m[2]]||1):NaN
  }
  const releases=[]
  for(const [en,name] of due){
    let rows=page.filter(x=>x.eventName===en)
    if(rows.length>1)rows=rows.filter(x=>valid(num(val(x.consensus))))
    if(rows.length!==1)continue
    const r=rows[0],fc=val(r.consensus),act=val(r.actual),prev=val(r.previous)
    if(!valid(num(act)))continue
    const dir=fc.endsWith("%")===act.endsWith("%")?Math.sign(num(act)-num(fc))||0:0
    releases.push({name,fc,act,prev,dir})
  }
  if(releases.length){
    d.econ=releases.slice(0,4)
    d.notice=(d.notice||"").replace("발표치 미수신 · Forex Factory 일정 기준","나스닥 발표치").replace("경제지표 미수신","나스닥 발표치")
  }
}
async function quote(t){
  for(const host of ["query1","query2"]){
    try{
      const raw=await json("https://"+host+".finance.yahoo.com/v8/finance/chart/"+encodeURIComponent(t)+"?range=1mo&interval=1d&includePrePost=false")
      const a=raw.chart.result[0], q=a.indicators.quote[0]
      const rows=a.timestamp.map((ts,i)=>({day:eastern(ts*1000).day,close:q.close[i],low:q.low[i],high:q.high[i]}))
        .filter(x=>valid(x.close)&&(x.day<today.day||x.day===today.day&&today.hour>=16))
      const last=rows.pop(), prev=rows.pop()
      if(last&&prev&&prev.close>0){
        const chg=last.close-prev.close
        return {...last,t,chg,pct:100*chg/prev.close}
      }
    }catch(e){}
  }
  return null
}
function usable(d){
  return !!(d&&/^\d{4}-\d\d-\d\d$/.test(d.day)&&d.day<=today.day&&Date.parse(d.at)<=now+60000&&
    Array.isArray(d.idx)&&d.idx.length===2&&d.idx.every(x=>x&&(x.close===null||valid(x.close)&&x.close>0))&&
    Array.isArray(d.stocks)&&d.stocks.length===4&&tickers.every((t,i)=>d.stocks[i]?.t===t)&&
    d.stocks.every(s=>(s.close==null||valid(s.close)&&s.close>0)&&(s.pc==null||valid(s.pc)&&s.pc>=0))&&
    (d.econ==null||Array.isArray(d.econ)&&d.econ.every(e=>typeof e?.name==="string"))&&
    (d.news==null||Array.isArray(d.news)&&d.news.every(n=>typeof n?.title==="string"))&&
    (d.direct||typeof d.mood?.head==="string"))
}
// Older caches may contain a price recap in place of an explanation.
function priceRecap(x){
  return /(?:전날|전일)\s*(?:보다|대비)\s*[+-]?\d|종가는? 장중|달러로 마감|상세 시세 보기|관련 뉴스 보기|전일 종가|마감 원인 미확인/.test([x.why,x.short].join(" "))
}
function complete(d){
  return usable(d)&&!d.direct&&d.idx.every(i=>valid(i.close))&&
    d.stocks.every(s=>valid(s.close)&&valid(s.pc)&&s.short&&s.why&&!priceRecap(s)&&!["unconfirmed","context"].includes(s.whyKind)&&d.news?.filter(n=>n.t===s.t).length===5)&&
    ["sum","up","down"].every(k=>typeof d.mood[k]==="string"&&d.mood[k].trim().split("\n").length>=3)&&
    d.econ?.some(e=>e.act&&e.act!=="–")
}
function saveState(file,value){
  try{fm.writeString(file,JSON.stringify(value))}catch(e){}
}
function remember(d){
  if(!usable(d))return
  // A direct quote or incomplete refresh must not destroy the last full report.
  if(complete(d)){
    const prior=readState(path+".good")
    if(!complete(prior)||d.day>prior.day||d.day===prior.day&&Date.parse(d.at)>Date.parse(prior.at)){
      saveState(path+".good",d)
    }
  }
  saveState(path,d)
}
function storedReport(){
  const main=readState(path), good=readState(path+".good")
  if(complete(good)&&(!usable(main)||main.direct||good.day>main.day||
     good.day===main.day&&(!complete(main)||Date.parse(good.at)>Date.parse(main.at)))){
    return {...good,saved:true}
  }
  return usable(main)?main:null
}
async function market(){
  const old=storedReport()
  // A button tap fetches the published report alongside the four live readings.
  // Leave the six historical chart requests to a normal background render.
  let [feed,rows]=await Promise.all([
    json(FEED+"?refresh="+(manual?now:Math.floor(now/300000))),
    action==="refresh"?[]:Promise.all(symbols.map(quote))
  ])
  if(!usable(feed)||feed.direct)feed=null
  let backup=false
  if(!feed&&(!old||old.direct||old.day<today.day||action!=="refresh")){
    const spare=await json(BACKUP)
    if(complete(spare)){feed=spare;backup=true}
  }
  const day=rows.filter(Boolean).map(r=>r.day).sort().pop()
  if(feed){
    const fill=(x,i)=>{
      const fresh=rows[i]
      const cached=old?.day===feed.day?(i<2?old.idx[i]:old.stocks[i-2]):null
      const q=fresh?.day===feed.day?fresh:cached
      if(!valid(x.close)&&valid(q?.close))Object.assign(x,{close:q.close,pct:q.pct,low:q.low,high:q.high,chg:q.chg})
      if(i>=2&&cached&&!old.direct){
        if(!valid(x.pc)&&valid(cached.pc))x.pc=cached.pc
        if(!x.event&&cached.event)x.event=cached.event
        if((!x.short||!x.why||["context","unconfirmed"].includes(x.whyKind))&&
           cached.t===x.t&&valid(x.close)&&cached.close===x.close&&cached.pct===x.pct&&
           cached.short&&cached.why&&!priceRecap(cached)&&
           ["company","market"].includes(cached.whyKind)&&cached.whySources?.length){
          for(const k of ["short","why","whyKind","whySources"])x[k]=cached[k]
        }
      }
    }
    feed.idx.forEach(fill)
    feed.stocks.forEach((s,i)=>fill(s,i+2))
    if(old?.day===feed.day&&!old.direct){
      feed.mood=feed.mood||{}
      for(const k of ["head","sum","up","down"]){
        if(!feed.mood[k]&&old.mood?.[k])feed.mood[k]=old.mood[k]
      }
      if(!feed.news?.length&&old.news?.length)feed.news=old.news
    }
  }
  let d=feed, source=backup?"백업 보고서":"마감 보고서"
  if(old&&(!d||!old.direct&&(old.day>d.day||old.day===d.day&&
      (Date.parse(old.at)>Date.parse(d.at)||complete(old)&&!complete(d))))){
    d=old;source="저장본"
  }
  // Show the dated report as a unit if feeds are delayed. Never attach
  // yesterday's stories or option ratios to today's individual stock prices.
  if(d)d.saved=source!=="마감 보고서"||!!(day&&day>d.day)
  if(day&&(!d||d.direct&&day>=d.day)){
    const values=rows.map((r,i)=>r&&r.day===day?r:d&&d.day===day?(i<2?d.idx[i]:d.stocks[i-2]):{t:symbols[i]})
    if(values.slice(0,2).every(r=>valid(r.close))){
      d={day,at:new Date(now).toISOString(),direct:true,idx:values.slice(0,2),stocks:values.slice(2)}
      source="Yahoo"
    }
  }
  if(d&&old?.day===d.day&&!d.direct&&old.econ?.some(e=>e.act&&e.act!=="–")&&!d.econ?.some(e=>e.act&&e.act!=="–")){
    d.econ=old.econ
  }
  return {d:d||{day:"",idx:[{},{}],stocks:tickers.map(t=>({t}))},source:d?source:"시세 연결 실패"}
}
// Button actions run separately from the normal WidgetKit render.
const pages=["home","market","econ",...tickers]
const action=args.widgetAction?.id
const inWidget=!!action||config.runsInWidget
const statePath=path+"."+encodeURIComponent(Script.name())+".view"
function readState(file){
  try{return JSON.parse(fm.readString(file))}catch(e){return null}
}
const previous=readState(statePath)
const age=now-previous?.at
let page=pages.includes(previous?.page)&&age>=0&&age<30*60000?previous.page:"home"
if(pages.includes(action))page=action
if(inWidget&&action)saveState(statePath,{page,at:now})
const quick=inWidget&&action!=="refresh"&&(!!action||age>=0&&age<15000)
let mode=args.queryParameters?.view||(args.shortcutParameter==="refresh"?"background":"")
if(!inWidget&&!mode){
  const a=new Alert()
  a.title="주식 대시보드"
  for(const s of ["대형 위젯 미리보기","시세 및 상세 보기","지금 새로고침"])a.addAction(s)
  a.addCancelAction("닫기")
  mode=["preview","market","refresh"][await a.presentSheet()]||"exit"
}
const manual=action==="refresh"||mode==="refresh"||mode==="background"
const midnight=Date.parse(seoul.slice(0,10)+"T00:00:00+09:00")
const minutes=Math.floor((now-midnight)/60000)
const weekdayKST=new Date(seoul).getUTCDay()
const morning=weekdayKST>=2&&weekdayKST<=6&&minutes>=300&&minutes<480
function nextRefresh(){
  const interval=morning?5:15
  const next=midnight+(Math.floor(minutes/interval)+1)*interval*60000
  // The timer gains a digit at 00:10, 01:00 and 10:00 KST.
  const boundary=[10,60,600,1440].find(m=>m>minutes)
  return new Date(Math.min(midnight+boundary*60000,next)+2000)
}
// Header prices never replace the close used by the morning report.
async function liveIndex(symbol){
  const url="https://query1.finance.yahoo.com/v8/finance/chart/"+encodeURIComponent(symbol)+"?range=1d&interval=1m&includePrePost=false"
  const meta=(await json(url))?.chart?.result?.[0]?.meta
  const close=meta?.regularMarketPrice, prior=meta?.chartPreviousClose??meta?.previousClose
  if(!valid(close)||close<=0||!valid(prior)||prior<=0||!valid(meta?.regularMarketTime)){
    const id=symbol==="^GSPC"?".INX":".IXIC"
    const q=(await json("https://api.stock.naver.com/index/"+id+"/price?pageSize=5&page=1"))?.[0]
    const ts=Date.parse(q?.localTradedAt),price=Number(String(q?.closePrice).replace(/,/g,""))
    const rate=parseFloat(q?.fluctuationsRatio)
    if(q?.worldIndexSymbol!==id||!valid(ts)||ts>now+60000||!valid(price)||price<=0||!valid(rate))return null
    return {day:eastern(ts).day,ts,close:price,pct:rate,secondary:true}
  }
  const ts=meta.regularMarketTime*1000
  if(ts>now+60000)return null
  return {day:eastern(ts).day,ts,close,pct:100*(close-prior)/prior}
}
async function bitcoinPrice(){
  const primary=await json("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd,krw&include_24hr_change=true")
  if(valid(primary?.bitcoin?.usd)&&primary.bitcoin.usd>0&&valid(primary.bitcoin.usd_24h_change))return primary
  const stats=await json("https://api.exchange.coinbase.com/products/BTC-USD/stats")
  const open=Number(stats?.open), last=Number(stats?.last)
  if(valid(open)&&valid(last)&&open>0&&last>0){
    return {bitcoin:{usd:last,usd_24h_change:100*(last/open-1),exchange:"Coinbase"}}
  }
  return null
}
async function current(key,url,validData){
  const file=path+"."+key
  let last
  try{last=JSON.parse(fm.readString(file))}catch(e){}
  if(!manual&&last&&now-last.at>=0&&now-last.at<60000&&validData(last.data))return last
  const data=typeof url==="function"?await url():await json(url)
  if(validData(data)&&!(data.ts&&last?.data?.ts>data.ts)){
    const item={data,at:Date.now()}
    try{fm.writeString(file,JSON.stringify(item))}catch(e){}
    return item
  }
  const fallback=last&&now-last.at<3600000&&validData(last.data)?{...last,stored:true}:{data:null,stored:true}
  try{fm.writeString(file,JSON.stringify(fallback))}catch(e){}
  return fallback
}
async function run(){

  const cached=quick&&storedReport()
  const local=quick&&usable(cached)
  // A tap runs a short action followed by a separate WidgetKit render.
  // The next render reads the report saved by the button action.
  const readLive=(key,url,validate)=>local?(readState(path+"."+key)||{stored:true}):current(key,url,validate)
  const [{d,source},btcResult,wxResult,...quotes]=await Promise.all([
    local?{d:cached,source:"저장본"}:market(),
    readLive("btc",bitcoinPrice,x=>valid(x?.bitcoin?.usd)),
    readLive("weather","https://api.open-meteo.com/v1/forecast?latitude=37.57&longitude=126.98&current=temperature_2m,weather_code,is_day&daily=temperature_2m_max,temperature_2m_min&forecast_days=1&timezone=Asia%2FSeoul",x=>valid(x?.current?.temperature_2m)),
    ...symbols.slice(0,2).map((symbol,i)=>readLive("index"+i,()=>liveIndex(symbol),x=>valid(x?.close)&&valid(x?.pct)))
  ])
  if(action==="refresh"){
    remember(d)
    saveState(statePath,{page:"home",at:Date.now(),refreshed:true})
    return
  }
  const layout=String(args.widgetParameter||"").trim().toLowerCase()
  if(!local&&layout!=="compact")try{await fillEconomy(d)}catch(e){}
  const bitcoin=btcResult.data,weather=wxResult.data
  if(!local)remember(d)
  if(mode==="background")return
  const b=bitcoin?.bitcoin||{}, c=weather?.current||{}, code=c.weather_code
  const sky=code===0?"맑음":code<=2?"구름":code===3?"흐림":code<=48?"안개":code>=95?"뇌우":code>=71&&code<=77||code>=85?"눈":"비"
  const wx=valid(c.temperature_2m)?"서울 "+sky+" "+fmt(c.temperature_2m,0)+"°":"서울 –"
  const stale=!!d.day&&now-Date.parse(d.at)>76*3600000
  const label=(stale?"⚠ 갱신 확인 · ":"")+source+(d.day?" · "+d.day.slice(5).replace("-","/")+" 마감":"")
  const mood=d.mood||{}
  function stockNote(x,detail=false){
    if(priceRecap(x)||x.whyKind==="unconfirmed")return ""
    return (detail&&x.why)||x.short||""
  }
  const indices=quotes.map(({data,stored},i)=>{
    const usableQuote=data&&data.day>=d.day
    const x=usableQuote?data:d.idx[i]
    return {...x,name:i===0?"S&P 500":"나스닥",stored:stored||!usableQuote||!!data?.secondary}
  })
  indices.push({name:"BTC",close:b.usd,pct:b.usd_24h_change,stored:btcResult.stored})
  if(config.runsInWidget||mode==="preview"||mode==="refresh"){
    const w=new ListWidget()
    const small=layout==="small"
    const link=t=>"scriptable:///run?scriptName="+encodeURIComponent(Script.name())+"&view="+t
    if(small||layout==="compact")w.backgroundColor=new Color("#0B0B0D")
    w.setPadding(10,12,10,12)
    w.refreshAfterDate=nextRefresh()
    const interactive=config.runsInWidget&&!small&&layout!=="compact"&&typeof w.addButton==="function"
    if(!interactive)w.url=link("market")
    function row(parent){
      const r=parent.addStack()
      r.layoutHorizontally()
      r.centerAlignContent()
      return r
    }
    function compactButton(parent,title,id){
      // Leave width intrinsic so Scriptable has room for the entire symbol.
      // "native" restores the unframed V5 controls on devices with larger text.
      if(layout==="native"){
        parent.addButton(title,{id})
        return
      }
      const buttonRow=row(parent)
      buttonRow.size=new Size(0,30)
      buttonRow.addButton(title,{id})
    }
    function txt(p,s,n=11,color=white,bold=false){
      const v=p.addText(String(s))
      v.font=bold?Font.boldSystemFont(n):Font.systemFont(n)
      v.textColor=new Color(color)
      v.lineLimit=1
      v.minimumScaleFactor=.55
    }
    if(small||layout==="compact"){
      let h=row(w)
      txt(h,small?label:seoul.slice(5,10).replace("-","/")+"  "+seoul.slice(11,16)+"   "+wx,11,white,true)
      if(!small){h.addSpacer();txt(h,label,10,stale||!d.day?yellow:gray)}
      w.addSpacer()
      const board=row(w)
      for(const [i,x] of indices.entries()){
        if(small&&i===1)continue
        if(i)board.addSpacer()
        const col=board.addStack()
        col.layoutVertically()
        txt(col,x.name,10,gray,true)
        txt(col,(i===2?"$":"")+fmt(x.close,i===2?0:2),12,white,true)
        txt(col,pct(x.pct),11,tone(x.pct),true)
      }
      for(const x of d.stocks){
        w.addSpacer()
        const box=w.addStack()
        box.layoutVertically()
        if(!small)box.url=link(x.t)
        const r=row(box)
        txt(r,x.t,11,white,true);r.addSpacer()
        if(!small){txt(r,"$"+fmt(x.close),11,white,true);r.addSpacer()}
        txt(r,(small?"":signed(x.chg)+"   ")+pct(x.pct),11,tone(x.pct),true)
      }
    }else{
      // Some tall widgets report a compact family. Default to portrait.
      const standard=!config.runsInWidget||layout==="large"||(interactive&&config.widgetFamily==="large"&&layout!=="tall")
      const width=typeof Device==="undefined"?390:Device.screenSize().width
      const scale=Math.min(1.09,Math.max(.86,width/390))
      const events=d.stocks.filter(x=>x.event).length
      const size=standard?(events>1?9.1:10):13.1*scale
      const edge=standard?10:19*scale
      w.setPadding(standard?8:25*scale,edge,standard?8:30*scale,edge)
      const gradient=new LinearGradient()
      gradient.colors=[new Color("#202023"),new Color("#0C0C0E")]
      gradient.locations=[0,1]
      w.backgroundGradient=gradient
      const text=(p,s,n=1,c=white,bold=false)=>txt(p,s,size*n,c,bold)
      const gap=()=>w.addSpacer()
      const marker=v=>!valid(v)||v===0?"":v>0?"▲ ":"▼ "
      const percent=v=>valid(v)?marker(v)+fmt(Math.abs(v))+"%":"–"
      if(interactive&&page!=="home"){
        const top=row(w)
        compactButton(top,"‹","home")
        top.addSpacer(8)
        text(top,page==="market"?"시장 시황":page==="econ"?"경제지표":page,1.16,white,true)
        top.addSpacer()
        text(top,d.day?d.day.slice(5).replace("-","/")+" 마감":"날짜 미확인",.92,gray)
        function paragraph(parent,value,factor=1,color=white){
          const v=parent.addText(String(value))
          v.font=Font.systemFont(size*factor)
          v.textColor=new Color(color)
          v.minimumScaleFactor=.7
        }
        w.addSpacer(standard?6:14)
        if(page==="market"){
          const parts=[["개요 · "+(mood.head||"미국장"),mood.sum,yellow],["▲ 상승 요인",mood.up,tone(1)],["▼ 하락 요인",mood.down,tone(-1)]]
          for(const [title,body,color] of parts){
            const section=w.addStack()
            section.layoutVertically()
            text(section,title,1,color,true)
            section.addSpacer(3)
            paragraph(section,body||"확인된 내용이 없습니다.",standard ? .93 : .99,body?white:gray)
            gap()
          }
        }else if(page==="econ"){
          const items=Array.isArray(d.econ)?d.econ.slice(0,4):[]
          if(!items.length)paragraph(w,"확인된 발표 자료가 없습니다.")
          for(const e of items){
            const section=w.addStack()
            section.layoutVertically()
            text(section,e.name,1.1,white,true)
            section.addSpacer(4)
            const r=row(section)
            text(r,"예상 "+e.fc,1,gray)
            r.addSpacer()
            text(r,"결과 "+e.act,1.07,e.dir?tone(e.dir):white,true)
            r.addSpacer()
            text(r,"이전 "+e.prev,1,gray)
            gap()
          }
          text(w,"빨강은 예상 상회 · 파랑은 예상 하회 · – 미확인",.86,gray)
          gap()
        }else{
          const x=d.stocks.find(s=>s.t===page)
          const headline=row(w)
          text(headline,"$"+fmt(x.close),1.85,white,true)
          headline.addSpacer()
          text(headline,marker(x.chg)+(valid(x.chg)?fmt(Math.abs(x.chg)):"–")+" ("+(valid(x.pct)?fmt(Math.abs(x.pct))+"%":"–")+")",1.1,tone(x.pct),true)
          w.addSpacer(4)
          text(w,"저 "+fmt(x.low)+" · 고 "+fmt(x.high)+" · 풋/콜 "+pc(x.pc),.94,gray)
          if(x.event)text(w,"📅 "+x.event,.96,yellow,true)
          w.addSpacer(5)
          const articles=(Array.isArray(d.news)?d.news:[]).filter(n=>n.t===page).slice(0,5)
          const dense=articles.reduce((n,a)=>n+String(a.title).length,0)>170
          const detail=stockNote(x,true)
          if(detail)paragraph(w,"📌 "+detail,dense ? .84 : .94)
          gap()
          if(!articles.length)text(w,"관련 뉴스 미수신",1,gray)
          for(const n of articles){
            const item=w.addStack()
            item.layoutVertically()
            if(/^https:\/\//i.test(n.url))item.url=n.url
            paragraph(item,n.title,dense ? .78 : .94)
            text(item," └ "+(n.src||"출처")+(item.url?" ↗":""),.86,gray)
            gap()
          }
        }
        Script.setWidget(w)
        return
      }
      const h=row(w)
      // WidgetDate omits leading zeros and the entire hour before 01:00.
      if(typeof h.addDate==="function"){
        const clockBox=row(h)
        clockBox.size=new Size(70*scale,0)
        clockBox.spacing=0
        const prefix=minutes<10?"00:0":minutes<60?"00:":minutes<600?"0":""
        if(prefix)text(clockBox,prefix,1.09,white,true)
        const clock=clockBox.addDate(new Date(midnight))
        clock.applyTimerStyle()
        clock.font=Font.boldSystemFont(size*1.09)
        clock.textColor=new Color(white)
        clock.lineLimit=1
        clock.minimumScaleFactor=.72
      }else text(h,seoul.slice(11,19),1.09,white,true)
      h.addSpacer(6)
      const weekday="일월화수목금토"[new Date(seoul).getUTCDay()]
      text(h,seoul.slice(5,10).replace("-",".")+" "+weekday,1,gray)
      h.addSpacer()
      const night=c.is_day===0
      const icon=code===0?(night?"🌙":"☀️"):code<=2?(night?"☁️":"⛅️"):code===3?"☁️":code<=48?"🌫️":code>=95?"⛈️":sky==="눈"?"🌨️":"🌧️"
      const temp=v=>valid(v)?fmt(v,0)+"°":"–"
      if(valid(c.temperature_2m)){
        text(h,(wxResult.stored?"⚠ ":icon+" ")+temp(c.temperature_2m))
        text(h," "+temp(weather?.daily?.temperature_2m_max?.[0])+"/"+temp(weather?.daily?.temperature_2m_min?.[0]),1,gray)
      }else text(h,"서울 –",1,gray)
      h.addSpacer(standard?3:6)
      const reload=h.addStack()
      if(interactive)compactButton(reload,"↻","refresh")
      else{
        reload.url=link("refresh")
        reload.setPadding(3,6,3,6)
        text(reload,"↻",1.36,gray)
      }
      gap()
      const board=row(w)
      for(const [i,x] of indices.entries()){
        if(i)board.addSpacer()
        const col=board.addStack()
        col.layoutVertically()
        const r=row(col)
        text(r,["S&P","나스닥","BTC"][i]+(x.stored?" ⚠ ":" "),.93,gray)
        text(r,percent(x.pct),.95,tone(x.pct),true)
        text(col,(i===2?"$":"")+fmt(x.close,i===2?0:2),1.11,white,true)
      }
      gap()
      if(!standard&&!interactive)w.addSpacer(8)
      const bar=row(w)
      if(!interactive)bar.url=link("market")
      const expected=new Date(Date.parse(today.day)-(today.hour<16?86400000:0))
      while([0,6].includes(expected.getUTCDay()))expected.setUTCDate(expected.getUTCDate()-1)
      const priorDay=d.day&&d.day<expected.toISOString().slice(0,10)
      const stamp=d.day?d.day.slice(5).replace("-","/"):""
      const heading=!d.day?"⚠ 연결 확인":d.saved?stamp+" 저장본":d.direct||stale?"⚠ "+stamp+" 마감":priorDay?stamp+" 마감":"시황"
      text(bar,heading+"  ",1,yellow,true)
      text(bar,mood.head||(d.direct?"시세만 수신 · 시황 대기":"시황 미수신"),.99)
      bar.addSpacer()
      if(interactive)compactButton(bar,"›","market")
      else text(bar,"〉",1,gray)
      gap()
      const econ=Array.isArray(d.econ)?d.econ:[]
      const pair=econ.filter(e=>/미시간.*(기대|물가)/.test(e.name))
      const shown=pair.length===2?pair:econ.slice(0,2)
      function tableLine(label,values,dir,header){
        const line=row(w)
        if(!interactive)line.url=link("market")
        text(line,label,.96,header?gray:white,header)
        if(interactive&&header){line.addSpacer(6);compactButton(line,"›","econ")}
        line.addSpacer()
        for(const [i,v] of values.entries()){
          const cell=row(line)
          cell.size=new Size((standard?46:50)*scale,0)
          cell.addSpacer()
          text(cell,v||"–",.96,header?gray:i===1&&dir?tone(dir):white)
        }
      }
      tableLine("경제지표",["예상","결과","이전"],0,true)
      for(const e of shown){
        const name=e.name.replace("1년 기대물가","1년 기대인플레").replace("5년 기대물가","장기 기대인플레")
        tableLine(name,[e.fc,e.act,e.prev],e.dir,false)
      }
      if(!shown.length)text(w,"확인된 발표 자료 없음",.95,gray)
      for(const x of d.stocks){
        gap()
        if(!standard&&!interactive)w.addSpacer(5)
        const box=w.addStack()
        box.layoutVertically()
        if(!interactive)box.url=link(x.t)
        const r=row(box)
        text(r,x.t,1.04,white,true)
        r.addSpacer(9)
        text(r,"$"+fmt(x.close),1.02,white,true)
        r.addSpacer()
        const delta=valid(x.chg)?marker(x.chg)+fmt(Math.abs(x.chg)):"–"
        const rate=valid(x.pct)?fmt(Math.abs(x.pct))+"%":"–"
        text(r,delta+" ("+rate+")",1.01,tone(x.pct),true)
        if(interactive){r.addSpacer(7);compactButton(r,"›",x.t)}
        text(box,"저 "+fmt(x.low)+" · 고 "+fmt(x.high)+" · 풋/콜 "+pc(x.pc),.98,gray)
        if(x.event){
          const container=row(box)
          const band=row(container)
          band.backgroundColor=new Color("#403100")
          band.cornerRadius=4
          text(band,"  📅 "+x.event+"  ",.96,yellow,true)
          container.addSpacer()
        }
        const reason=stockNote(x)
        if(reason)text(box,"📌 "+reason,.98,"#D1D1D6")
      }
    }
    if(manual&&!config.runsInWidget){
      const status=[source+(d.day?" "+d.day.slice(5):""),btcResult.stored?(bitcoin?"BTC 저장본":"BTC 실패"):"BTC 조회",wxResult.stored?(weather?"날씨 저장본":"날씨 실패"):"날씨 조회"]
      w.addSpacer(3)
      txt(w,seoul.slice(11,16)+" · "+status.join(" · "),9,gray)
    }
    if(config.runsInWidget)Script.setWidget(w)
    else await w.presentLarge()
    return
  }
  const esc=v=>String(v??"–").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")
  const change=x=>'<span style="color:'+tone(x.pct)+'">'+pct(x.pct)+'</span>'
  let html='<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{background:#0b0b0d;color:white;font:16px/1.55 -apple-system;padding:12px;overflow-wrap:anywhere}section{background:#1c1c1f;border-radius:16px;padding:16px;margin:12px 0}b,h3{color:#ffd60a}h2,h3{margin:6px 0}a{color:white;text-decoration:none;display:block;margin-top:15px}small{display:block;color:#acaeb8}span{float:right}</style>'
  html+='<b>'+esc(label)+'</b><h2>미국장 '+esc(d.day)+'</h2>'+wx+' · '+seoul.slice(11,16)+' KST'
  for(const x of indices)html+='<div>'+x.name+'　'+fmt(x.close)+change(x)+'</div>'
  html+='<small>BTC 24시간 변동 · '+(b.exchange?esc(b.exchange):'₩'+fmt(b.krw,0))+'</small>'
  if(indices.slice(0,2).some(x=>x.stored))html+="<small>⚠ 지수 조회 지연 · 저장값 또는 최근 종가 표시</small>"
  if(wxResult.stored||btcResult.stored)html+="<p>⚠ "+(wxResult.stored?"날씨 ":"")+(btcResult.stored?"BTC ":"")+"조회 실패 · 저장된 값이 있으면 표시합니다.</p>"
  if(d.notice)html+="<p>"+esc(d.notice)+"</p>"
  if(!mood.head)html+='<p>해당 거래일의 보고서가 아직 없습니다. GitHub Actions의 Dashboard 실행 결과를 확인하세요.</p>'
  let summary='<section><h2>'+esc(mood.head?"시황 · "+mood.head:"시장 시황")+'</h2>'
  for(const [k,title] of [["sum","개요"],["up","상승 요인"],["down","하락 요인"]])if(mood[k])summary+='<h3>'+title+'</h3>'+esc(mood[k]).replace(/\n/g,"<br>")
  if(d.econ?.length)summary+='<h3>미국 경제지표</h3>'
  for(const e of Array.isArray(d.econ)?d.econ:[])summary+='<p>'+esc(e.name)+'<br>예상 '+esc(e.fc)+' · <strong style="color:'+tone(e.dir)+'">결과 '+esc(e.act)+'</strong> · 이전 '+esc(e.prev)+'</p>'
  summary+='</section>'
  if(mood.head||mood.sum||mood.up||mood.down||d.econ?.length)html+=summary
  const ordered=d.stocks.slice().sort((a,b)=>Number(b.t===mode)-Number(a.t===mode))
  for(const x of ordered){
    html+='<section><h2>'+esc(x.t)+change(x)+'</h2>$'+fmt(x.close)+'　('+signed(x.chg)+')<small>저 '+fmt(x.low)+' · 고 '+fmt(x.high)+' · 풋/콜 '+pc(x.pc)+'</small>'
    if(x.event)html+='<b>'+esc(x.event)+'</b>'
    const detail=stockNote(x,true)
    if(detail)html+='<p>'+esc(detail)+'</p>'
    for(const n of (Array.isArray(d.news)?d.news:[]).filter(n=>n.t===x.t)){
      const ok=/^https:\/\//i.test(n.url)
      html+='<a '+(ok?'href="'+esc(n.url)+'"':'')+'>'+esc(n.title)+'<small>└ '+esc(n.src)+(ok?' ↗':'')+'</small></a>'
    }
    html+='</section>'
  }
  const web=new WebView()
  await web.loadHTML(html)
  await web.present()
}
// Scriptable performs a normal render after each button action.
if(mode!=="exit"&&(!action||action==="refresh"))await run()
Script.complete()
