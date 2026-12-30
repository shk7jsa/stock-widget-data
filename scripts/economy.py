"""US releases by New York date. Never infer a date from an undated Nasdaq row."""
import csv
import datetime as dt
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
CHICAGO = "Chicago PMI"
CRUDE = "Crude Oil Inventories"
# Nasdaq reuses these names for index levels, monthly and annual changes.
# They are discovery hints only. Require a dated, frequency-specific release.
FHFA = "House Price Index"
CASE_SHILLER = "S&P/CS HPI Composite - 20 n.s.a."
HPI = {FHFA, CASE_SHILLER}
REQUIRE_DATE = HPI | {CHICAGO, CRUDE}
FHFA_LABEL = "FHFA 주택가격 전월비"
CS_LABEL = "케이스실러 20도시 전년비"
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
    (CHICAGO,"시카고 PMI","chicago-pmi-38",CHICAGO),
    ("Initial Jobless Claims","신규 실업수당","initial-jobless-claims-294","Unemployment Claims"),
    ("Michigan Consumer Sentiment","미시간 소비심리","michigan-consumer-sentiment-320","UoM Consumer Sentiment"),
    ("Michigan 1-Year Inflation Expectations","미시간 1년 기대물가","michigan-inflation-expectations-389","UoM Inflation Expectations"),
    ("Michigan 5-Year Inflation Expectations","미시간 5년 기대물가","","UoM Inflation Expectations"),
    ("US Leading Index","경기선행지수","","CB Leading Index m/m"),
    ("Current Account","경상수지","","Current Account"),
    ("Philadelphia Fed Manufacturing Index","필라델피아 연은","","Philly Fed Manufacturing Index"),
    ("Building Permits","건축허가","","Building Permits"),
    ("Housing Starts","주택착공","","Housing Starts"),
    (FHFA,FHFA_LABEL,"house-price-index-327","HPI m/m"),
    (CASE_SHILLER,CS_LABEL,"s-p-cs-hpi-composite-20-nsa-329","S&P/CS Composite-20 HPI y/y"),
    ("CB Consumer Confidence","소비자신뢰","","CB Consumer Confidence"),
    ("Durable Goods Orders","내구재 주문","","Durable Goods Orders m/m"),
    ("JOLTs Job Openings","구인 건수","","JOLTS Job Openings"),
    ("ADP Nonfarm Employment Change","ADP 민간고용","","ADP Non-Farm Employment Change"),
    ("Industrial Production","산업생산","","Industrial Production m/m"),
    ("Existing Home Sales","기존주택판매","","Existing Home Sales"),
    ("New Home Sales","신규주택판매","","New Home Sales"),
    ("Trade Balance","무역수지","","Trade Balance"),
    (CRUDE,"원유 재고","crude-oil-inventories-75",CRUDE),
]
DATED_LABELS={label for en,label,_,_ in SERIES if en in REQUIRE_DATE}


def nyday(value):
    try:
        stamp=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return stamp.astimezone(NY).date().isoformat() if stamp.tzinfo else None
    except (ValueError,AttributeError,TypeError,OverflowError):
        return None

def number(value):
    m=re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+))([KMBT%]?)",str(value).strip().replace(",","").replace("−","-"))
    if m:
        return Decimal(m[1])*10**{"K":3,"M":6,"B":9,"T":12}.get(m[2],0),m[2]=="%"

def row(label,actual,forecast,previous):
    def reading(x):
        v=number(x)
        if label=="시카고 PMI" and (not v or v[1] or not 0<=v[0]<=100 or re.search(r"[KMBT]",str(x))):
            return None
        if label=="원유 재고" and not str(x).strip().endswith(("M","K")):
            return None
        return v
    a=reading(actual)
    if not a:
        return None
    def valid(x):
        v=reading(x)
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
        if label in (FHFA_LABEL,CS_LABEL) and item.get("unit")!="%":
            return
        if label=="시카고 PMI" and item.get("unit") not in ("",None):
            return
        if label=="원유 재고" and item.get("unit")!="M":
            return
        def fmt(key):
            value=item.get(key)
            if type(value) in (float,int):
                return format(value,"."+str(min(int(item.get("precision",2)),5))+"f")+(item.get("unit") or "")
        return row(label,fmt("actual"),fmt("forecast"),fmt("previous"))
    except (ValueError,KeyError,TypeError,AttributeError):
        return


def eia_inventories(day,fetch,event):
    """Calculate the released weekly change in commercial US crude, excluding SPR."""
    page=fetch("https://ir.eia.gov/wpsr/psw00.csv",raw=True,timeout=6)
    if not isinstance(page,str):
        return
    released=dt.date.fromisoformat(day)
    levels={}
    # The EIA CSV is in thousands of barrels. The widget displays millions.
    for line in csv.DictReader(page.lstrip("\ufeff").splitlines()):
        if (line.get("Release_Date")!=day or line.get("Sourcekey")!="WCESTUS1"
                or line.get("Region")!="U.S."):
            continue
        val=number(line.get("Value"))
        if (not val or val[1] or not re.fullmatch(r"\d+(?:\.0+)?",line["Value"])
                or val[0]<=0 or (line.get("Suppression_Flag") or "").strip()):
            continue
        try:
            stamp=dt.date.fromisoformat(line["Date"])
        except (TypeError,ValueError,KeyError):
            continue
        if stamp in levels and levels[stamp]!=val[0]:
            return
        levels[stamp]=val[0]
    if not levels:
        return
    end=max(levels)
    week=dt.timedelta(days=7)
    if end.weekday()!=4 or not 3<=(released-end).days<=7 or end-week not in levels:
        return
    def delta(date):
        return f"{(levels[date]-levels[date-week])/1000:.3f}M"
    prior=delta(end-week) if end-week*2 in levels else event.get("previous")
    return row("원유 재고",delta(end),event.get("forecast"),prior)


def chicago_release(day,fetch,event):
    """Use a dated report for the current month, never a calendar forecast."""
    page=fetch("https://tradingeconomics.com/united-states/chicago-pmi",raw=True,timeout=6) or ""
    period=dt.date.fromisoformat(day).strftime("%B %Y")
    for entry in re.split(r'class="[^"]*te-stream-repeater[^"]*"',page)[1:]:
        stamp=re.search(r'class="te-stream-date">\s*([\d-]+)\s*<',entry)
        if not stamp or stamp[1]!=day:
            continue
        text=" ".join(html.unescape(re.sub("<[^>]*>"," ",entry)).split())
        value=re.search(r"(?:The )?Chicago (?:Business Barometer|PMI) "
                        r"(?:rose|fell|increased|decreased|declined|edged up|edged down|jumped|dropped|slipped|climbed)"
                        r"(?: by)?(?: \d+(?:\.\d+)? points)? to (\d+(?:\.\d+)?)"
                        r"(?: points)? in "+period+r"\b",text)
        if value and 0<=float(value[1])<=100:
            return row("시카고 PMI",value[1],event.get("forecast"),event.get("previous"))


def optional_release(fn,*args):
    """One malformed, blocked or timed-out provider must not erase other releases."""
    try:
        return fn(*args)
    except (OSError,TypeError,AttributeError,ValueError,IndexError,KeyError,csv.Error,OverflowError):
        return None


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
        if en not in HPI:
            translations.setdefault(en,label)
    translations.update({"House Price Index MoM":FHFA_LABEL,"S&P/Case-Shiller 20-City Home Price YoY":CS_LABEL,
                         "EIA Crude Oil Stocks Change":"원유 재고"})
    for e in events or []:
        if not isinstance(e,dict) or e.get("country")!="US" or nyday(e.get("date"))!=day or e.get("actual") is None:
            continue
        title=re.sub(r" (Final|Prel|Adv|2nd Est|3rd Est)$","",e.get("title",""))
        if title in HPI or (title not in translations and not e.get("importance",0)):
            continue
        if translations.get(title) in (FHFA_LABEL, CS_LABEL) and e.get("unit")!="%":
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


def fhfa_release(day,fetch,event):
    """Use the agency's dated release, including any revision to the prior month."""
    base="https://www.fhfa.gov/news/news-release"
    listing=fetch(base,raw=True,timeout=6) or ""
    for entry in re.split(r"<time\b",listing)[1:]:
        stamp=re.search(r'datetime="([^"]+)"',entry)
        link=re.search(r'href="/news/news-release/(fhfa-house-price-index-[a-z0-9.-]+)"',entry)
        if not stamp or nyday(stamp[1])!=day or not link:
            continue
        page=fetch(base+"/"+link[1],raw=True,timeout=6) or ""
        text=" ".join(html.unescape(re.sub("<[^>]*>"," ",page)).split())
        release=dt.date.fromisoformat(day).strftime("%m/%d/%Y")
        stamp=re.search(r"for immediate release "+release+r"\b",text,re.I)
        if not stamp:
            continue
        lead=text[stamp.end():stamp.end()+650]
        move=re.search(r"U\.S\. house prices [^,]{1,80}, (up|down) (\d+\.\d+) percent from the previous month",lead,re.I)
        if not move:
            continue
        change=("-" if move[1].lower()=="down" else "")+move[2]+"%"
        prior=re.search(r"previously reported .{1,80}? was revised (?:upward|up|downward|down) to ([+-]?\d+\.\d+) percent",lead,re.I)
        return row(FHFA_LABEL,change,event.get("forecast"),prior[1]+"%" if prior else event.get("previous"))


def economic_rows(day,fetch):
    def nas(date):
        try:
            result=fetch("https://api.nasdaq.com/api/calendar/economicevents?date="+date) or {}
            return [r for r in ((result.get("data") or {}).get("rows") or [])
                    if isinstance(r,dict) and r.get("country")=="United States"
                    and isinstance(r.get("eventName"),str) and number(r.get("actual"))]
        except (OSError,ValueError,AttributeError,TypeError):
            return []
    target=dt.date.fromisoformat(day)
    following=str(target+dt.timedelta(days=1))
    with ThreadPoolExecutor(4) as pool:
        pages=list(pool.map(nas,[day,following]))
        ff=optional_release(fetch,"https://nfs.faireconomy.media/ff_calendar_thisweek.json") or []
        events={e["title"]:e for e in (ff if isinstance(ff,list) else []) if isinstance(e,dict)
                and e.get("country")=="USD" and isinstance(e.get("title"),str) and nyday(e.get("date"))==day}
        def scheduled(alias):
            if alias in ("HPI m/m","S&P/CS Composite-20 HPI y/y",CHICAGO,CRUDE):
                return events.get(alias)
            return events.get(alias) or next((v for k,v in events.items()
                   if k.lower().endswith(alias.lower()) and not k.startswith("Core ")),None)
        due={en for en,_,_,alias in SERIES if scheduled(alias)}
        names={r["eventName"] for page in pages for r in page}
        # A search hint never makes a series due or verifies its release.
        search=names|due
        if not events:
            if target.weekday() in (2,3):
                search.add(CRUDE)
            if target.day>=25:
                search.add(CHICAGO)
        tasks={en:pool.submit(optional_release,investing,fetch,slug,label,day) for en,label,slug,_ in SERIES
               if slug and (en in search or not names and not due)}
        oil=pool.submit(optional_release,eia_inventories,day,fetch,events.get(CRUDE,{})) if CRUDE in search else None
        verified={en:f.result() for en,f in tasks.items()}
        investing_count=sum(bool(x) for x in verified.values())
        if not verified.get(CHICAGO) and CHICAGO in search:
            verified[CHICAGO]=optional_release(chicago_release,day,fetch,events.get(CHICAGO,{}))
        if oil and (official:=oil.result()):
            market=verified.get(CRUDE)
            if market and market["fc"]!="–":
                official=row(official["name"],official["act"],market["fc"],official["prev"])
            verified[CRUDE]=official
    if not verified.get(FHFA) and FHFA in due:
        verified[FHFA]=optional_release(fhfa_release,day,fetch,events["HPI m/m"])
    # Adjacent requests can return a prior day's releases. Require a unique match.
    def score(page):
        hits=set()
        for r in page:
            en=r["eventName"]
            if en in REQUIRE_DATE:
                continue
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
        if not item and en in due and en not in REQUIRE_DATE:
            if len(rows)>1:
                rows=[r for r in rows if number(r.get("consensus"))]
            if len(rows)==1:
                r=rows[0]
                item=row(label,r["actual"],r.get("consensus"),r.get("previous"))
        if item:
            result.append(item)
    planned={label for en,label,_,_ in SERIES if en in due}
    def need_more():
        return len(result)<4 or bool((planned & DATED_LABELS)-{x["name"] for x in result})
    if need_more():
        for extra in optional_release(tradingview,day,fetch) or []:
            if all(extra["name"]!=x["name"] for x in result):
                result.append(extra)
    if need_more():
        fallback=optional_release(marketwatch,day,fetch) or []
        print("MarketWatch dated releases:",len(fallback))
        for extra in fallback:
            if all(extra["name"]!=x["name"] for x in result):
                result.append(extra)
    if need_more():
        for extra in optional_release(official_releases,day,fetch,events) or []:
            if all(extra["name"]!=x["name"] for x in result):
                result.append(extra)
    # Keep a missing scheduled release visible for the next retry even
    # if its companion series succeeded. Forecasts are never actual readings.
    empty=not result
    for en,label,_,alias in SERIES:
        if en not in due or "5-Year" in en or (not empty and en not in REQUIRE_DATE):
            continue
        if any(x["name"]==label for x in result):
            continue
        e=scheduled(alias)
        result.append(dict(name=label,act="–",prev=e.get("previous") or "–",fc=e.get("forecast") or "–",dir=0))
    # Optional indicators cannot crowd a scheduled reading out of the widget.
    result.sort(key=lambda item:item["name"] not in planned)
    print("Economic releases",day,"Nasdaq matches",scores,"Investing.com",investing_count,"FF schedule",len(due),result[:4])
    return result[:4]


def merge_releases(prior, fresh):
    """Keep same-session published values when another source only lists estimates."""
    rows={}
    for item in [*prior,*fresh]:
        name=item["name"]
        if name not in rows or number(item.get("act")):
            rows[name]=item
    ranked=list(rows.values())
    if len(ranked)>4:
        ranked.sort(key=lambda x:(x["name"] not in DATED_LABELS,not number(x.get("act"))))
    return sorted(ranked[:4],key=lambda x:not number(x.get("act")))


def release_notice(rows):
    if not rows:
        return "경제지표 미수신"
    count=sum(bool(number(r.get("act"))) for r in rows)
    if not count:
        return "발표치 미수신 · Forex Factory 일정 기준"
    if count<len(rows):
        return "일부 경제지표 발표치 미수신"
    return ""
