"""US releases by New York date. Never infer a date from an undated Nasdaq row."""
import datetime as dt
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
# Nasdaq label, Korean label, Investing.com release, Forex Factory label.
SERIES = [
    ("Nonfarm Payrolls","비농업 고용","nonfarm-payrolls-227","Non-Farm Employment Change"),
    ("Unemployment Rate","실업률","unemployment-rate-300","Unemployment Rate"),
    ("Core CPI","근원 CPI 전월비","core-cpi-56","Core CPI m/m"),
    ("CPI","CPI 전월비","cpi-69","CPI m/m"),
    ("Core PCE Price Index","근원 PCE 전월비","core-pce-price-index-61","Core PCE Price Index m/m"),
    ("GDP","GDP 성장률","gdp-375","GDP q/q"),
    ("Fed Interest Rate Decision","기준금리","interest-rate-decision-168","Federal Funds Rate"),
    ("PPI","PPI 전월비","ppi-238","PPI m/m"),
    ("Retail Sales","소매판매 전월비","retail-sales-256","Retail Sales m/m"),
    ("ISM Manufacturing PMI","ISM 제조업","ism-manufacturing-pmi-173","ISM Manufacturing PMI"),
    ("ISM Non-Manufacturing PMI","ISM 서비스업","ism-non-manufacturing-pmi-176","ISM Services PMI"),
    ("Initial Jobless Claims","신규 실업수당","initial-jobless-claims-294","Unemployment Claims"),
    ("Michigan Consumer Sentiment","미시간 소비심리","michigan-consumer-sentiment-320","UoM Consumer Sentiment"),
    ("Michigan 1-Year Inflation Expectations","미시간 1년 기대물가","michigan-inflation-expectations-389","UoM Inflation Expectations"),
    ("Michigan 5-Year Inflation Expectations","미시간 5년 기대물가","","UoM Inflation Expectations"),
    ("US Leading Index","경기선행지수","","CB Leading Index m/m"),
    ("Current Account","경상수지","","Current Account"),
    ("Philadelphia Fed Manufacturing Index","필라델피아 연은","","Philly Fed Manufacturing Index"),
    ("Building Permits","건축허가","","Building Permits"),
    ("Housing Starts","주택착공","","Housing Starts"),
    ("CB Consumer Confidence","소비자신뢰","","CB Consumer Confidence"),
    ("Durable Goods Orders","내구재 주문","","Durable Goods Orders m/m"),
    ("JOLTs Job Openings","구인 건수","","JOLTS Job Openings"),
    ("ADP Nonfarm Employment Change","ADP 민간고용","","ADP Non-Farm Employment Change"),
    ("Industrial Production","산업생산","","Industrial Production m/m"),
    ("Existing Home Sales","기존주택판매","","Existing Home Sales"),
    ("New Home Sales","신규주택판매","","New Home Sales"),
    ("Trade Balance","무역수지","","Trade Balance"),
    ("Crude Oil Inventories","원유 재고","","Crude Oil Inventories"),
]
def nyday(value):
    try:
        return dt.datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(NY).date().isoformat()
    except (ValueError,AttributeError):
        return None

def number(value):
    m=re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+))([KMBT%]?)",str(value).strip().replace(",","").replace("−","-"))
    if m:
        return Decimal(m[1])*10**{"K":3,"M":6,"B":9,"T":12}.get(m[2],0),m[2]=="%"

def row(label,actual,forecast,previous):
    a=number(actual)
    if not a:
        return None
    def valid(x):
        v=number(x)
        return str(x).strip() if v and v[1]==a[1] else "–"
    f=number(valid(forecast))
    return dict(name=label,act=valid(actual),fc=valid(forecast),prev=valid(previous),
                dir=(int(a[0]>f[0])-int(a[0]<f[0])) if f else 0)

def investing(fetch,slug,label,day):
    page=fetch("https://www.investing.com/economic-calendar/"+slug,raw=True) or ""
    if not re.search(r"<title[^>]*>United States ",page):
        return
    match=re.search(r'"latest_release"\s*:\s*(\{[^{}]+\})',page)
    if not match:
        return
    try:
        item=json.loads(match[1])
        if nyday(item.get("occurrence_time"))!=day or str(item["event_id"])!=slug.split("-")[-1]:
            return
        def fmt(key):
            value=item.get(key)
            if value is not None:
                return format(value,"."+str(min(int(item.get("precision",2)),5))+"f")+(item.get("unit") or "")
        return row(label,fmt("actual"),fmt("forecast"),fmt("previous"))
    except (ValueError,KeyError,TypeError):
        return

def tradingview(day,fetch):
    url="https://economic-calendar.tradingview.com/events?from="+day+"T05:00:00.000Z&to="+day+"T23:59:59.000Z&countries=US"
    response=fetch(url) or {}
    events=response.get("result",[]) if isinstance(response,dict) else []
    out=[]
    translations={"Michigan Consumer Sentiment":"미시간 소비심리","Michigan Inflation Expectations":"미시간 1년 기대물가",
                  "Michigan 5 Year Inflation Expectations":"미시간 5년 기대물가","CB Leading Index MoM":"경기선행지수",
                  "Non Farm Payrolls":"비농업 고용","Inflation Rate YoY":"CPI 전년비","Core Inflation Rate YoY":"근원 CPI 전년비",
                  "Inflation Rate MoM":"CPI 전월비","Core Inflation Rate MoM":"근원 CPI 전월비","GDP Growth Rate QoQ":"GDP 성장률"}
    for en,label,_,_ in SERIES:
        translations.setdefault(en,label)
    for e in events or []:
        if e.get("country")!="US" or nyday(e.get("date"))!=day or e.get("actual") is None:
            continue
        title=re.sub(r" (Final|Prel|Adv|2nd Est|3rd Est)$","",e.get("title",""))
        if title not in translations and not e.get("importance",0):
            continue
        def fmt(key):
            value=e.get(key)
            if value is not None:
                return str(value)+(e.get("unit") or "")
        item=row(translations.get(title,title),fmt("actual"),fmt("forecast"),fmt("previous"))
        if item:
            out.append((e.get("importance") or 0,item))
    print("TradingView releases:",len(out))
    return [x[1] for x in sorted(out,key=lambda x:-x[0])]

# Keep release, forecast and comparison together. GDP revisions compare with
# the preceding estimate in this calendar, not the preceding quarter.
MW_NAMES = {
    "PCE Core Price Idx, M/M%": "근원 PCE 전월비",
    "Advance GDP": "GDP 성장률", "1st estimate GDP": "GDP 성장률",
    "2nd estimate GDP": "GDP 성장률", "3rd estimate GDP": "GDP 성장률",
    "Weekly Jobless Claims": "신규 실업수당",
    "Durable Goods": "내구재 주문",
    "Conference Bd - Consumer Confidence": "소비자신뢰",
    "New Home Sales": "신규주택판매", "Existing Home Sales": "기존주택판매",
    "PCE Price Idx, M/M%": "PCE 전월비", "PCE Price Idx, Y/Y%": "PCE 전년비",
    "PCE Core Price Idx, Y/Y%": "근원 PCE 전년비",
    "Personal Income, M/M%": "개인소득 전월비", "Consumer Spending, M/M%": "개인소비 전월비",
    "Wholesale Inventories": "도매재고", "Retail Inventories": "소매재고",
    "Advance U.S. Trade Balance in Goods": "상품 무역수지 잠정치",
    "Chicago Business Barometer - ISM-Chicago Business Survey - Chicago PMI": "시카고 PMI",
    "Unemployment Rate": "실업률", "Nonfarm Payrolls": "비농업 고용",
    "CPI, M/M%": "CPI 전월비", "Core CPI, M/M%": "근원 CPI 전월비",
    "PPI, M/M%": "PPI 전월비", "Retail Sales, M/M%": "소매판매 전월비",
    "ISM Manufacturing Index": "ISM 제조업", "ISM Services Index": "ISM 서비스업",
    "Housing Starts": "주택착공", "Building Permits": "건축허가",
}


def marketwatch(day,fetch):
    page=fetch("https://www.marketwatch.com/economy-politics/calendar",raw=True,timeout=8) or ""
    match=re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',page,re.S)
    if not match:
        return []
    try:
        days=json.loads(match[1])["props"]["pageProps"]["calendarData"]
        by_name={}
        for group in days:
            if group.get("id")!=day:
                continue
            for event in group["events"]:
                name=MW_NAMES.get(event.get("report"))
                if not name or event.get("date")!=day or nyday(event.get("dateGMT"))!=day:
                    continue
                release=row(name,event.get("actual"),event.get("forecast"),event.get("previous"))
                if release:
                    by_name[name]=release
        return [by_name[k] for k in dict.fromkeys(MW_NAMES.values()) if k in by_name]
    except (ValueError,TypeError,AttributeError,KeyError):
        return []


def official_releases(day,fetch,events):
    """Use dated agency releases. Schedule data supplies forecasts, never actuals."""
    date=dt.date.fromisoformat(day)
    stamp=date.strftime("%B ")+str(date.day)+date.strftime(", %Y")
    def clean(page):
        raw=re.sub(r"<!--.*?-->|<(script|style).*?</\1>", " ",page or "", flags=re.I|re.S)
        return " ".join(html.unescape(re.sub("<[^>]*>"," ",raw)).split())
    def item(name,title,act,previous=None):
        event=events.get(title,{})
        return row(name,act,event.get("forecast"),previous or event.get("previous"))
    def change(match):
        return ("-" if match[1]=="decreased" else "")+match[2]+"%"
    def gdp():
        text=clean(fetch("https://www.bea.gov/data/gdp/gross-domestic-product",raw=True,timeout=7))
        if "Current release: "+stamp not in text:
            return []
        m=re.search(r"Q[1-4] \d{4} \([^)]+\) ([+-]?[\d.]+%) Q[1-4] \d{4} ([+-]?[\d.]+%) Real gross domestic product",text)
        if not m:
            return []
        alias=next((k for k in events if k.endswith("GDP q/q")),"")
        return [item("GDP 성장률",alias,m[1].lstrip("+"),m[2].lstrip("+"))]
    def pce():
        releases=fetch("https://www.bea.gov/news/current-releases",raw=True,timeout=7) or ""
        link=re.search(r'href="(/news/\d{4}/personal-income-and-outlays-[a-z]+-\d{4})"',releases)
        if not link:
            return []
        text=clean(fetch("https://www.bea.gov"+link[1],raw=True,timeout=7))
        if not re.search(stamp+r" BEA [\d—–-]+ Personal Income and Outlays",text):
            return []
        month=text.partition("From the preceding month,")[2].partition("From the same month one year ago")[0][:380]
        m=re.search(r"Excluding food and energy, the PCE price index (increased|decreased) ([\d.]+) percent",month)
        results=[item("근원 PCE 전월비","Core PCE Price Index m/m",change(m))] if m else []
        m=re.search(r"personal consumption expenditures \(PCE\) (increased|decreased) \$[\d,.]+ billion \(([\d.]+) percent\)",text)
        if m:
            results.append(item("개인소비 전월비","Personal Spending m/m",change(m)))
        return results
    def durable():
        text=clean(fetch("https://www.census.gov/manufacturing/m3/adv/current/index.html",raw=True,timeout=7))
        if not re.search(r"FOR IMMEDIATE RELEASE: \w+, "+stamp+" Monthly Advance Report on Durable Goods",text):
            return []
        m=re.search(r"New orders for manufactured durable goods in [^.]{1,140}? (increased|decreased) \$[\d,.]+ billion or ([\d.]+) percent",text)
        if not m:
            return []
        prev=re.search(r"This followed a ([\d.]+) percent \w+ (increase|decrease)",text[m.end():m.end()+220])
        earlier=(("-" if prev[2]=="decrease" else "")+prev[1]+"%") if prev else None
        return [item("내구재 주문","Durable Goods Orders m/m",change(m),earlier)]
    sources=[]
    if any(k.endswith("GDP q/q") for k in events):
        sources.append(gdp)
    if "Core PCE Price Index m/m" in events:
        sources.append(pce)
    if "Durable Goods Orders m/m" in events:
        sources.append(durable)
    with ThreadPoolExecutor(3) as pool:
        found=[v for group in pool.map(lambda source:source(),sources) for v in group if v]
    order=["근원 PCE 전월비","GDP 성장률","내구재 주문","개인소비 전월비"]
    return sorted(found,key=lambda r:order.index(r["name"]))


def economic_rows(day,fetch):
    def nas(date):
        result=fetch("https://api.nasdaq.com/api/calendar/economicevents?date="+date) or {}
        return [r for r in ((result.get("data") or {}).get("rows") or [])
                if r.get("country")=="United States" and number(r.get("actual"))]
    following=str(dt.date.fromisoformat(day)+dt.timedelta(days=1))
    with ThreadPoolExecutor(4) as pool:
        pages=list(pool.map(nas,[day,following]))
        ff=fetch("https://nfs.faireconomy.media/ff_calendar_thisweek.json") or []
        events={e["title"]:e for e in ff if isinstance(e,dict) and e.get("country")=="USD"
                and e.get("title") and nyday(e.get("date"))==day}
        def scheduled(alias):
            return events.get(alias) or next((v for k,v in events.items()
                   if k.lower().endswith(alias.lower()) and not k.startswith("Core ")),None)
        due={en for en,_,_,alias in SERIES if scheduled(alias)}
        names={r["eventName"] for page in pages for r in page}
        tasks={en:pool.submit(investing,fetch,slug,label,day) for en,label,slug,_ in SERIES
               if slug and (en in names or en in due or not names and not due)}
        verified={en:f.result() for en,f in tasks.items()}
    # Adjacent requests can return a prior day's releases. Require a unique match.
    def score(page):
        hits=set()
        for r in page:
            en=r["eventName"]
            v=verified.get(en)
            if v and number(v["act"])==number(r["actual"]):
                hits.add((en,2))
            elif en in due and not v:
                hits.add((en,1))
        return sum(x[1] for x in hits)
    scores=list(map(score,pages))
    chosen=pages[scores.index(max(scores))] if scores[0]!=scores[1] else []
    result=[]
    for en,label,slug,alias in SERIES:
        rows=[r for r in chosen if r["eventName"]==en]
        item=verified.get(en)
        if not item and en in due:
            if len(rows)>1:
                rows=[r for r in rows if number(r.get("consensus"))]
            if len(rows)==1:
                r=rows[0]
                item=row(label,r["actual"],r.get("consensus"),r.get("previous"))
        if item:
            result.append(item)
    if len(result)<4:
        for extra in tradingview(day,fetch):
            if all(extra["name"]!=x["name"] for x in result):
                result.append(extra)
    if len(result)<4:
        fallback=marketwatch(day,fetch)
        print("MarketWatch dated releases:",len(fallback))
        for extra in fallback:
            if all(extra["name"]!=x["name"] for x in result):
                result.append(extra)
    if len(result)<4:
        for extra in official_releases(day,fetch,events):
            if all(extra["name"]!=x["name"] for x in result):
                result.append(extra)
    if not result:
        # The weekly feed is a schedule. Its previous reading can be a preliminary value.
        for en,label,_,alias in SERIES:
            if en not in due or "5-Year" in en:
                continue
            e=scheduled(alias)
            result.append(dict(name=label,act="–",prev=e.get("previous") or "–",fc=e.get("forecast") or "–",dir=0))
    print("Economic releases",day,"Nasdaq matches",scores,"Investing.com",sum(bool(x) for x in verified.values()),"FF schedule",len(due),result[:4])
    return result[:4]


def merge_releases(prior, fresh):
    """Keep same-session published values when another source only lists estimates."""
    rows={}
    for item in [*prior,*fresh]:
        name=item["name"]
        if name not in rows or number(item.get("act")):
            rows[name]=item
    return sorted(rows.values(),key=lambda x:not number(x.get("act")))[:4]
