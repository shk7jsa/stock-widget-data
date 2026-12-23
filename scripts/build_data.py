"""Build the public iOS dashboard. Run from repository root."""
import datetime as dt
import html
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from newsroom import korean_feed, priority, similar, tidy, canonical, NOISE, blurb
from editor import analyze, translated_news, complete_section, supplement, SECTIONS

NY = ZoneInfo("America/New_York")
now = dt.datetime.now(NY)
tickers = ["GOOGL", "AMZN", "NVDA", "SPCX"]
names = ["Alphabet|Google|구글|알파벳", "Amazon|아마존|AWS", "Nvidia|엔비디아", "SpaceX|Starship|Starlink|스페이스X|스타십|스타링크"]
key = os.getenv("FINNHUB_API_KEY")
target = Path("dashboard.json")


def fetch(url, headers=None, raw=False, payload=None, timeout=12):
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36", **(headers or {})},
                      data=json.dumps(payload).encode() if payload else None)
        with urlopen(req, timeout=timeout) as r:
            data = r.read().decode("utf-8", "replace")
            return data if raw else json.loads(data)
    except Exception as exc:
        print("Unavailable", url.split("/")[2], getattr(exc, "code", type(exc).__name__))
        return None


def fin(path):
    if key:
        value=fetch("https://finnhub.io/api/v1/"+path, {"X-Finnhub-Token": key})
        print("Finnhub",path.split("?")[0], "unavailable" if value is None else "ok")
        return value


def date(ts):
    return dt.datetime.fromtimestamp(ts, NY).date().isoformat()


def recent_close(t):
    # Daily candles sometimes lag a full session. Five-day chartPreviousClose
    # is the close BEFORE that window. Only previousClose refers to yesterday.
    try:
        data=fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(t)}?range=5d&interval=1m")
        m=data["chart"]["result"][0]["meta"]
        ts=m["regularMarketTime"]
        end=m["currentTradingPeriod"]["regular"]["end"]
        if m["symbol"]!=t or ts<end or date(ts)!=date(end) or ts>now.timestamp():
            return None, {}
        price,prev=m["regularMarketPrice"],m["previousClose"]
        low,high=m["regularMarketDayLow"],m["regularMarketDayHigh"]
        if not (0<low<=price<=high and prev>0):
            return None, {}
        return date(ts),dict(close=round(price,2),low=round(low,2),high=round(high,2),
                             pct=round(100*(price/prev-1),2),chg=round(price-prev,2))
    except (TypeError,KeyError,IndexError,ValueError):
        return None, {}


def chart(t):
    d,values=daily(t)
    if now.hour>=16 and d!=str(now.date()):
        latest,q=recent_close(t)
        if latest and (not d or latest>d):
            return latest,q
    return d,values


def daily(t):
    for host in ("query1", "query2"):
        try:
            res = fetch(f"https://{host}.finance.yahoo.com/v8/finance/chart/{quote(t)}?range=1mo&interval=1d")
            data = res["chart"]["result"][0]
            q = data["indicators"]["quote"][0]
            rows = [(date(ts), i) for i, ts in enumerate(data["timestamp"])
                    if q["close"][i] and (date(ts) < str(now.date()) or now.hour >= 16)]
            (prev, j), (day, i) = rows[-2:]
            c, p = q["close"][i], q["close"][j]
            return day, dict(close=round(c, 2), pct=round(100*(c/p-1), 2),
                             chg=round(c-p, 2), low=round(q["low"][i], 2), high=round(q["high"][i], 2))
        except (TypeError, KeyError, IndexError, ValueError):
            continue
    try:
        if t.startswith("^"):
            series = {"^GSPC":"SP500","^IXIC":"NASDAQCOM"}[t]
            csv = fetch("https://fred.stlouisfed.org/graph/fredgraph.csv?id="+series, raw=True)
            rows = [line.split(",") for line in csv.splitlines()[1:] if line.split(",")[-1] not in ("",".")]
            day, c = rows[-1]
            return day, dict(close=float(c), pct=round(100*(float(c)/float(rows[-2][1])-1),2))
        rows = fetch(f"https://api.stockanalysis.com/api/symbol/s/{t}/history?range=1M")["data"]
        a,b = rows[:2]
        return a["t"],dict(close=a["c"],low=a["l"],high=a["h"],chg=round(a["c"]-b["c"],2),pct=round(100*(a["c"]/b["c"]-1),2))
    except (AttributeError,ValueError,IndexError,KeyError,TypeError):
        return None, {}


def clean(s):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", s)).split())


def telegram(channel):
    page = fetch("https://t.me/s/"+channel, raw=True) or ""
    out = []
    for part in page.split('data-post="')[1:]:
        stamp = re.search(r'datetime="([^"]+)', part)
        msg = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', part, re.S)
        if stamp and msg and dt.datetime.fromisoformat(stamp[1]).astimezone(NY).date().isoformat() == day:
            out.append((clean(msg[1])[:6000], channel, "https://t.me/"+part.split('"')[0]))
    return out


def keep_consistent_close(stock, prior):
    # Do not change an already posted close for the same session on cent-level
    # feed discrepancies. Keep the matching change and percentage together.
    a, b = stock.get("close"), prior.get("close")
    if a and b and abs(a-b)<=.020001 and prior.get("pct") is not None:
        for field in ("close","pct","chg"):
            if prior.get(field) is not None:
                stock[field]=prior[field]


def collect(t):
    stock = dict(t=t, pc=None, event="", short="", why="", **prices[t])
    q = fin("quote?symbol="+t) or {}
    if q.get("c") and q.get("t") and date(q["t"]) == day:
        if stock.get("close") and abs(q["c"]-stock["close"]) > .02:
            print(t, "close mismatch")
            for k in ("close","low","high","chg","pct"):
                stock[k] = None
        elif not stock.get("close") and q.get("pc") and dt.datetime.fromtimestamp(q["t"],NY).hour>=16:
            stock.update(close=q["c"],low=q["l"],high=q["h"],chg=q.get("d"),pct=q.get("dp"))
    opt = clean(fetch("https://optioncharts.io/options/"+t, raw=True) or "")
    ratio = re.search(r"put[- /]call ratio of (\d+(?:\.\d+)?)", opt, re.I)
    if ratio and (now.date()-dt.date.fromisoformat(day)).days<=2 and (day<str(now.date()) or now.hour>=16):
        stock["pc"] = float(ratio[1])
    earnings = fin(f"calendar/earnings?symbol={t}&from={day}&to={end}") or {}
    dates = [e["date"] for e in earnings.get("earningsCalendar",[]) if e.get("symbol")==t and day<=e["date"]<=end]
    if dates:
        stock["event"] = min(dates)[5:].replace("-","/")+" 실적 발표 예정"
    for e in calendar:
        if day<=e["d"]<=end and t in e.get("s","") and e.get("k")!="econ":
            stock["event"] = (e["d"][5:].replace("-","/")+" "+e["n"])[:20]
            break
    candidates = korean_feed(t,day,fetch)
    items = fin(f"company-news?symbol={t}&from={day}&to={now.date()}")
    for n in items if isinstance(items,list) else []:
        if n.get("datetime") and date(n["datetime"])==day:
            candidates.append((n.get("headline"),n.get("source"),n.get("url"),n.get("summary")))
    rss = fetch(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={t}&region=US&lang=en-US",raw=True)
    try:
        for n in ET.fromstring(rss or "").iter("item"):
            if date(parsedate_to_datetime(n.findtext("pubDate")).timestamp())==day:
                candidates.append((n.findtext("title"),"Yahoo Finance",n.findtext("link"),n.findtext("description")))
    except (ET.ParseError,ValueError,TypeError):
        pass
    return stock, candidates


if __name__ == "__main__":
    print("Finnhub configured:",bool(key))
    calendar = json.loads(Path("data.json").read_text()).get("events",[])
    with ThreadPoolExecutor(6) as pool:
        symbols = ["^GSPC","^IXIC"]+tickers
        quotes = dict(zip(symbols,pool.map(chart,symbols)))
        old = json.loads(target.read_text()) if target.exists() else {}
        dates = [d for d, values in quotes.values() if d and d<=str(now.date()) and (now.hour>=16 or d<str(now.date()))]
        day = max((d for d in dates if dates.count(d)>=2),default=None)
        if not day:
            raise SystemExit("No consistent session date. Existing report retained.")
        print("Session",day,"Symbols",[t for t,(d,v) in quotes.items() if d==day])
        if old.get("day","")>day:
            raise SystemExit(0)
        if os.getenv("GITHUB_EVENT_NAME")=="schedule" and day!=str(now.date()):
            print("::warning::No new session yet or market closed. Retaining previous report.")
            raise SystemExit(0)
        end = str(dt.date.fromisoformat(day)+dt.timedelta(days=14))
        prices = {k:v if d==day else {} for k,(d,v) in quotes.items()}
        idx = [dict(name=n,close=prices[t].get("close"),pct=prices[t].get("pct")) for n,t in zip(["S&P500","나스닥"],symbols)]
        if old.get("day")==day:
            for i,x in enumerate(idx):
                if x["close"] is None:
                    idx[i]=old["idx"][i]
        channels = ["ehdwl","hana_us_stock","insidertracking","d_ticker"]
        posts = [p for group in pool.map(telegram,channels) for p in group]
        packs = list(pool.map(collect,tickers))
    company_notes=[v for v,c,u in posts if c=="ehdwl"]
    posts=[(text[:2600],channel,url) for text,channel,url in posts]
    market_posts=[p[0] for p in posts if re.search(r"미 증시|미국 증시|특징 종목|미국장|뉴욕증시|나스닥",p[0])]
    market_posts.sort(key=lambda text: (not bool(re.search(r"미 증시|특징 종목",text[:40])), -len(text)))
    market_posts.extend(text for text,channel,url in posts if channel=="ehdwl"
                        and text not in market_posts and "한국 증시 관련" not in text)
    brief=market_posts[:6]
    sources=[url for text,channel,url in posts if text in brief]
    stocks,news,seen = [],[],set()
    for (s,items),pattern in zip(packs,names):
        stocks.append(s)
        t=s["t"]
        related=[]
        for text,channel,url in posts:
            # A name in a long list of unrelated companies isn't a company story.
            bracket=re.search(r"\[([^\]]{12,110})\]",text)
            lead=tidy(bracket[1] if bracket else re.sub(r"^[^가-힣a-zA-Z0-9]+","",text).split(" - ")[0])
            if len(lead)<=125 and re.search(t+"|"+pattern,lead,re.I):
                related.append((lead,channel,url))
        candidates=sorted(related+items,key=lambda x:-priority(t,x[0] or ""))
        for title,src,url,*extra in candidates:
            if title and re.search(t+"|"+pattern,title,re.I) and url and canonical(url) and canonical(url) not in seen:
                if re.search(NOISE,title) or any(n["t"]==t and similar(t,title,n["title"]) for n in news):
                    continue
                seen.add(canonical(url))
                match=re.search(t+"|"+pattern,title,re.I)
                snippet=title[max(0,match.start()-35):match.start()+185] if len(title)>220 else title
                item=dict(t=t,title=snippet,src=(src or "뉴스")[:17],url=url)
                if extra and extra[0]:
                    summary=clean(extra[0])
                    summary=summary.removeprefix(title).strip()
                    if summary:
                        item["context"]=summary if len(summary)<=190 else summary[:190].rsplit(" ",1)[0]
                news.append(item)
            if sum(n["t"]==t for n in news)>=14:
                break
    raw = fin(f"calendar/economic?from={day}&to={day}") or {}
    econ=[]
    for e in raw.get("economicCalendar") or []:
        if e.get("country")!="US" or e.get("actual") is None:
            continue
        a,b=e["actual"],e.get("estimate")
        def val(x):
            return "–" if x is None else str(x)+(e.get("unit") or "")
        econ.append(dict(name=e["event"],act=val(a),fc=val(b),prev=val(e.get("prev")),dir=0 if b is None else int(a>b)-int(a<b)))
    from economy import economic_rows
    try:
        free=economic_rows(day,fetch)
    except Exception as exc:
        print("Calendar error",type(exc).__name__)
        free=[]
    econ=free if any(x["act"]!="–" for x in free) else (econ[:4] or free)
    print("Collected news:", {t:sum(x["t"]==t for x in news) for t in tickers})
    if old.get("day")==day:
        posted={x["t"]:x for x in old.get("stocks",[])}
        for stock in stocks:
            keep_consistent_close(stock,posted.get(stock["t"],{}))
    mood,titles=analyze(fetch,day,stocks,idx,brief,news,company_notes=company_notes)
    same=old.get("day")==day and os.getenv("PREVIEW")!="true"
    news=translated_news(news,titles,old.get("news",[]) if same else [])
    if same and not complete_section(mood["sum"]) and old.get("mood",{}).get("head"):
        mood["head"]=old["mood"]["head"]
    for k in SECTIONS:
        if not complete_section(mood[k]) and same:
            previous_text=old.get("mood",{}).get(k,"")
            if complete_section(previous_text):
                mood[k]=previous_text
        mood[k]=supplement(k,mood[k],idx,stocks,news)
    for s in stocks:
        if not s.get("short") or not s.get("why"):
            s["short"],s["why"]=blurb(s,[n for n in news if n["t"]==s["t"]])
    result=all(complete_section(mood[k]) for k in SECTIONS)
    print("Market sections:",{k:len(mood[k].splitlines()) for k in SECTIONS},"Korean articles:",len(news))
    if os.getenv("PREVIEW")=="true":
        print("Market review:",mood)
        for t in tickers:
            print("Example",t,next((n["title"] for n in news if n["t"]==t),""))
    notices=[]
    if old.get("day")==day:
        if sum(e.get("act")!="–" for e in old.get("econ",[]))>sum(e.get("act")!="–" for e in econ):
            econ=old["econ"]
        previous={x["t"]:x for x in old["stocks"]}
        for s in stocks:
            prior=previous.get(s["t"],{})
            if s["pc"] is None:
                s["pc"]=prior.get("pc")
            s["event"]=s["event"] or prior.get("event","")
    if econ and all(x["act"]=="–" for x in econ):
        notices.append("발표치 미수신 · Forex Factory 일정 기준")
    if not econ and not raw:
        notices.append("경제지표 미수신")
    if any(x["close"] is None for x in idx):
        notices.append("일부 지수는 기기에서 조회")
    if not result:
        raise SystemExit("Market text incomplete. Keep published data and retry at the next slot.")
    if len(news)<20:
        notices.append(f"확인된 뉴스 {len(news)}건")
    if not key:
        notices.append("Finnhub 키 미등록")
    if any(s["pc"] is None for s in stocks):
        notices.append("일부 풋/콜 미제공")
    report=dict(day=day,at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),idx=idx,stocks=stocks,
                mood=mood,marketSources=sources,econ=econ,news=news,notice=" · ".join(notices))
    if same:
        for s in stocks:
            prior=previous.get(s["t"],{})
            for field in ("close","low","high","pct","chg","short","why"):
                if s.get(field) in (None,""):
                    s[field]=prior.get(field)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(day,report["notice"],"Validated market text:",result)
