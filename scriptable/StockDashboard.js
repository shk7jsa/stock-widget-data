// Scriptable · 주식 대시보드
const FEED = "https://raw.githubusercontent.com/shk7jsa/stock-widget-data/main/dashboard.json"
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
const pc=x=>valid(x)?fmt(x)+" "+(x<.7?"콜 우세":x>1?"풋 우세":"중립"):"–"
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
    r.timeoutInterval=6
    r.headers={"User-Agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"}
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
  return d&&/^\d{4}-\d\d-\d\d$/.test(d.day)&&d.day<=today.day&&Date.parse(d.at)<=now+60000&&
    Array.isArray(d.idx)&&d.idx.length===2&&d.idx.every(x=>x&&(x.close===null||valid(x.close)))&&
    Array.isArray(d.stocks)&&tickers.every((t,i)=>d.stocks[i]&&d.stocks[i].t===t)
}
async function market(){
  let old=null
  try{old=JSON.parse(fm.readString(path))}catch(e){}
  if(!usable(old)) old=null
  let [feed,rows]=await Promise.all([json(FEED),Promise.all(symbols.map(quote))])
  if(!usable(feed)) feed=null

  const day=rows.filter(Boolean).map(r=>r.day).sort().pop()
  if(feed){
    const fill=(x,i)=>{
      const fresh=rows[i]
      const cached=old?.day===feed.day?(i<2?old.idx[i]:old.stocks[i-2]):null
      const q=fresh?.day===feed.day?fresh:cached
      if(!valid(x.close)&&valid(q?.close))Object.assign(x,{close:q.close,pct:q.pct,low:q.low,high:q.high,chg:q.chg})
    }
    feed.idx.forEach(fill)
    feed.stocks.forEach((s,i)=>fill(s,i+2))
  }
  let d=feed, source="마감 보고서"
  if(old&&(!d||old.day>d.day||old.day===d.day&&!old.direct&&old.at>d.at)){d=old;source="저장본"}
  if(day&&(!d||day>d.day||day===d.day&&d.direct)){
    const values=rows.map((r,i)=>r&&r.day===day?r:d&&d.day===day?(i<2?d.idx[i]:d.stocks[i-2]):{t:symbols[i]})
    if(values.slice(0,2).every(r=>valid(r.close))){
      d={day,at:day+"T21:00:00Z",direct:true,idx:values.slice(0,2),stocks:values.slice(2)}
      source="Yahoo"
    }
  }
  if(d&&d!==old)try{fm.writeString(path,JSON.stringify(d))}catch(e){}
  return {d:d||{day:"",idx:[{},{}],stocks:tickers.map(t=>({t}))},source:d?source:"시세 연결 실패"}
}
let mode=args.queryParameters.view||""
if(!config.runsInWidget&&!mode){
  const a=new Alert()
  a.title="주식 대시보드"
  for(const s of ["대형 위젯 미리보기","시세 및 상세 보기"])a.addAction(s)
  a.addCancelAction("닫기")
  mode=["preview","market"][await a.presentSheet()]||"exit"
}
async function run(){

  const [{d,source},bitcoin,weather]=await Promise.all([
    market(),
    json("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd,krw&include_24hr_change=true"),
    json("https://api.open-meteo.com/v1/forecast?latitude=37.57&longitude=126.98&current=temperature_2m,weather_code&timezone=Asia%2FSeoul")
  ])
  if(!config.runsInWidget||config.widgetFamily==="extraLarge")try{await fillEconomy(d)}catch(e){}
  const b=bitcoin?.bitcoin||{}, c=weather?.current||{}, code=c.weather_code
  const sky=code===0?"맑음":code<=2?"구름":code===3?"흐림":code<=48?"안개":code>=95?"뇌우":code>=71&&code<=77||code>=85?"눈":"비"
  const wx=valid(c.temperature_2m)?"서울 "+sky+" "+fmt(c.temperature_2m,0)+"°":"서울 –"
  const stale=!!d.day&&now-Date.parse(d.at)>76*3600000
  const label=(stale?"⚠ 갱신 확인 · ":"")+source+(d.day?" · "+d.day.slice(5).replace("-","/")+" 마감":"")
  const mood=d.mood||{}
  const indices=[{...d.idx[0],name:"S&P 500"},{...d.idx[1],name:"나스닥"},{name:"BTC",close:b.usd,pct:b.usd_24h_change}]
  if(config.runsInWidget||mode==="preview"){
    const w=new ListWidget(), family=config.widgetFamily||"large"
    const small=family==="small", big=family==="large"||family==="extraLarge"
    const link=t=>"scriptable:///run?scriptName="+encodeURIComponent(Script.name())+"&view="+t
    w.backgroundColor=new Color("#0B0B0D")
    w.setPadding(10,12,10,12)
    w.refreshAfterDate=new Date(now+900000)
    w.url=link("market")
    function row(parent){
      const r=parent.addStack()
      r.layoutHorizontally()
      r.centerAlignContent()
      return r
    }
    function txt(p,s,n=11,color=white,bold=false){
      const v=p.addText(String(s))
      v.font=bold?Font.boldSystemFont(n):Font.systemFont(n)
      v.textColor=new Color(color)
      v.lineLimit=1
      v.minimumScaleFactor=.55
    }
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
      txt(col,(i===2?"$":"")+fmt(x.close,i===2?0:2),big?15:12,white,true)
      txt(col,pct(x.pct),11,tone(x.pct),true)
    }
    if(big){
      w.addSpacer()
      const bar=row(w)
      bar.url=link("market")
      txt(bar,"시황  ›   "+(mood.head||"지수 및 종목 상세"),12,yellow,true)
      bar.addSpacer()
      txt(bar,d.direct?"종가 기준":"미국 정규장",10,gray)
      if(family==="extraLarge"&&Array.isArray(d.econ)){
        for(const e of d.econ.slice(0,4)){
          const r=row(w)
          txt(r,e.name,10);r.addSpacer()
          txt(r,"예상 "+e.fc+"     결과 "+e.act+"     이전 "+e.prev,10,tone(e.dir))
        }
        w.addSpacer(5)
      }
    }
    for(const x of d.stocks){
      w.addSpacer()
      const box=w.addStack()
      box.layoutVertically()
      if(!small)box.url=link(x.t)
      const r=row(box)
      txt(r,x.t,big?14:11,white,true);r.addSpacer()
      if(!small){txt(r,"$"+fmt(x.close),big?14:11,white,true);r.addSpacer()}
      txt(r,(small?"":signed(x.chg)+"   ")+pct(x.pct),big?13:11,tone(x.pct),true)
      if(big){
        const line=row(box)
        txt(line,"저 "+fmt(x.low)+"   고 "+fmt(x.high),11,gray)
        line.addSpacer();txt(line,"풋/콜 "+pc(x.pc),11,gray)
        if(x.event){
          const band=row(box)
          band.backgroundColor=new Color("#3A2E00")
          txt(band,"  "+x.event,10,yellow,true);band.addSpacer()
        }
        if(x.short)txt(box,"▸ "+x.short,11)
      }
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
  html+='<small>BTC 24시간 변동 · ₩'+fmt(b.krw,0)+'</small>'
  if(d.notice)html+="<p>"+esc(d.notice)+"</p>"
  if(!mood.head)html+='<p>해당 거래일의 보고서가 아직 없습니다. GitHub Actions의 Dashboard 실행 결과를 확인하세요.</p>'
  let summary='<section><h2>'+esc(mood.head||"미국장")+'</h2>'
  for(const [k,title] of [["sum","개요"],["up","상승 요인"],["down","하락 요인"]])if(mood[k])summary+='<h3>'+title+'</h3>'+esc(mood[k])
  if(d.econ?.length)summary+='<h3>미국 경제지표</h3>'
  for(const e of Array.isArray(d.econ)?d.econ:[])summary+='<p>'+esc(e.name)+'<br>예상 '+esc(e.fc)+' · <strong style="color:'+tone(e.dir)+'">결과 '+esc(e.act)+'</strong> · 이전 '+esc(e.prev)+'</p>'
  summary+='</section>'
  if((mood.head||d.econ?.length)&&!tickers.includes(mode))html+=summary
  const ordered=d.stocks.slice().sort((a,b)=>Number(b.t===mode)-Number(a.t===mode))
  for(const x of ordered){
    html+='<section><h2>'+esc(x.t)+change(x)+'</h2>$'+fmt(x.close)+'　('+signed(x.chg)+')<small>저 '+fmt(x.low)+' · 고 '+fmt(x.high)+' · 풋/콜 '+pc(x.pc)+'</small>'
    if(x.event)html+='<b>'+esc(x.event)+'</b>'
    if(x.why||x.short)html+='<p>'+esc(x.why||x.short)+'</p>'
    for(const n of (Array.isArray(d.news)?d.news:[]).filter(n=>n.t===x.t)){
      const ok=/^https:\/\//i.test(n.url)
      html+='<a '+(ok?'href="'+esc(n.url)+'"':'')+'>'+esc(n.title)+'<small>└ '+esc(n.src)+(ok?' ↗':'')+'</small></a>'
    }
    html+='</section>'
  }
  if((mood.head||d.econ?.length)&&tickers.includes(mode))html+=summary
  const web=new WebView()
  await web.loadHTML(html)
  await web.present()
}
if(mode!=="exit")await run()
Script.complete()
