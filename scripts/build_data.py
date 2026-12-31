"""Build the public iOS dashboard. Run from repository root."""
import datetime as dt
import html
import json
import os
import math
from functools import lru_cache
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from newsroom import korean_feed, priority, similar, tidy, canonical, NOISE
from drivers import add_background, apply_reason, ready
from driver_sources import Story, enrich, find_stories, in_session
from editor import analyze, translated_news, complete_section, supplement, headline, SECTIONS, include_closing_notes

NY = ZoneInfo("America/New_York")
now = dt.datetime.now(NY)
tickers = ["GOOGL", "AMZN", "NVDA", "SPCX"]
names = ["Alphabet|Google|구글|알파벳", "Amazon|아마존|AWS", "Nvidia|엔비디아", "SpaceX|Starship|Starlink|스페이스X|스타십|스타링크"]
key = os.getenv("FINNHUB_API_KEY")
target = Path(os.getenv("DASHBOARD_TARGET","dashboard.json"))


def optional(label, function, fallback, *args, **kwargs):
    """Isolate provider failures, including an unexpected response shape."""
    try:
        return function(*args, **kwargs)
    except Exception as exc:
        print("::warning::",label,"unavailable:",type(exc).__name__)
        return fallback


def quote_for(t):
    result=optional(t+" quote",chart,None,t)
    if result is None:
        result=optional(t+" secondary quote",naver_close,(None,{}),t)
    return result


def pack_for(t):
    base=dict(t=t,pc=None,event="",short="",why="",**prices[t])
    return optional(t+" details",collect,(base,[]),t)


def calendar_events():
    data=json.loads(Path("data.json").read_text())
    return [e for e in data.get("events",[]) if isinstance(e,dict)
            and isinstance(e.get("d"),str) and isinstance(e.get("n"),str)]



def fetch(url, headers=None, raw=False, payload=None, timeout=12):
    if os.getenv("DASHBOARD_FAST")=="1":
        if url.startswith("http://127.0.0.1:"):
            return None
        timeout=min(4,timeout)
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


def closing_hour(day):
    # Short sessions are collected at the usual 16:00 gate. Accept their
    # official 13:00 timestamps without accepting 13:00 quotes on normal days.
    if (day.month==12 and day.day==24 and day.weekday()<4
            or day.month==11 and day.weekday()==4 and 23<=day.day<=29
            or day.month==7 and day.day==3 and day.weekday()<4):
        return 13
    return 16


@lru_cache(maxsize=6)
def naver_close(t):
    """Only use dated, completed US sessions, never intraday or extended quotes."""
    index = t.startswith("^")
    symbol = {"^GSPC":".INX", "^IXIC":".IXIC"}.get(t, t+".O")
    kind = "index" if index else "stock"
    rows = fetch(f"https://api.stock.naver.com/{kind}/{symbol}/price?pageSize=5&page=1", timeout=6)
    def number(value):
        return float(str(value).replace(",", ""))
    try:
        a,b = rows[:2]
        stamp = dt.datetime.fromisoformat(a["localTradedAt"]).astimezone(NY)
        prev = dt.datetime.fromisoformat(b["localTradedAt"]).astimezone(NY)
        if (stamp > now or stamp.date() <= prev.date() or stamp.weekday() >= 5
                or stamp.hour < closing_hour(stamp.date()) or (index and a["worldIndexSymbol"] != symbol)):
            return None, {}
        close, prior = number(a["closePrice"]), number(b["closePrice"])
        low, high = number(a["lowPrice"]), number(a["highPrice"])
        chg = number(a["compareToPreviousClosePrice"])
        if not (0 < low <= close <= high and prior > 0 and abs(close-prior-chg) <= .011
                and all(math.isfinite(x) for x in (close,prior,low,high,chg))):
            return None, {}
        print("Naver close",t,stamp.date(),close)
        return str(stamp.date()), dict(close=close,low=low,high=high,chg=round(chg,2),
                                       pct=round(100*chg/prior,2))
    except (AttributeError,TypeError,KeyError,ValueError,IndexError):
        return None, {}


def nasdaq_composite():
    """Accept COMP only after the closing bell, for today's NY date."""
    today=now.astimezone(NY).date()
    if today.weekday()>=5 or now.astimezone(NY).hour<16:
        return None,{}
    url="https://api.nasdaq.com/api/quote/COMP/info?assetclass=index"
    raw=fetch(url,timeout=6)
    def number(value):
        return float(value.replace(",",""))
    try:
        data=raw["data"]
        quote=data["primaryData"]
        if (data["symbol"]!="COMP" or data["assetClass"]!="INDEX"
                or data.get("marketStatus") not in ("Market Closed","Global Trading Session","Closed","After-Hours")
                or dt.datetime.strptime(quote["lastTradeTimestamp"],"%b %d, %Y").date()!=today):
            return None,{}
        close=number(quote["lastSalePrice"])
        prior=number(data["keyStats"]["previousclose"]["value"])
        low,high=map(number,data["keyStats"]["dayrange"]["value"].split(" - "))
        diff=number(quote["netChange"])
        pct=number(quote["percentageChange"].removesuffix("%"))
        if not (0<low<=close<=high and prior>0 and abs(close-prior-diff)<=.011
                and abs(100*diff/prior-pct)<=.011 and all(math.isfinite(x) for x in (close,prior,low,high,diff,pct))):
            return None,{}
        print("Nasdaq COMP close",today,close)
        return str(today),dict(close=close,low=low,high=high,chg=diff,pct=pct)
    except (AttributeError,TypeError,KeyError,ValueError,OverflowError):
        return None,{}


def chart(t):
    d,values=daily(t)
    if now.hour>=16 and d!=str(now.date()):
        alternate,values2=naver_close(t)
        if alternate==str(now.date()):
            return alternate,values2
        if t=="^IXIC":
            session,comp=nasdaq_composite()
            if session:
                return session,comp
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
    alternate,values=naver_close(t)
    if alternate and (alternate==str(now.date()) or now.hour<16):
        return alternate,values
    try:
        if t.startswith("^"):
            series = {"^GSPC":"SP500","^IXIC":"NASDAQCOM"}[t]
            since=(now.date()-dt.timedelta(days=15)).isoformat()
            csv = fetch("https://fred.stlouisfed.org/graph/fredgraph.csv?id="+series+"&cosd="+since, raw=True,timeout=6)
            rows = [line.split(",") for line in csv.splitlines()[1:] if line.split(",")[-1] not in ("",".")]
            day, c = rows[-1]
            return day, dict(close=float(c), pct=round(100*(float(c)/float(rows[-2][1])-1),2))
        rows = fetch(f"https://api.stockanalysis.com/api/symbol/s/{t}/history?range=1M")["data"]
        a,b = rows[:2]
        return a["t"],dict(close=a["c"],low=a["l"],high=a["h"],chg=round(a["c"]-b["c"],2),pct=round(100*(a["c"]/b["c"]-1),2))
    except (AttributeError,ValueError,IndexError,KeyError,TypeError):
        return alternate,values


def clean(s):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", s)).split())


def same_us_brief(text,session):
    """A repost timestamp cannot change the US session named in its heading."""
    mark=re.match(r"^[^\w]*(?:(\d{4})[./-])?(\d{1,2})(?:[./-]|월\s*)(\d{1,2})일?"
                  r"(?:\s*\([월화수목금토일]\))?[\s\]*:·-]+"
                  r"(?:미(?:국)?\s*증시|뉴욕\s*증시|미국장|특징 종목)",text)
    if not mark:
        return True
    date=dt.date.fromisoformat(session)
    return (not mark[1] or int(mark[1])==date.year) and (int(mark[2]),int(mark[3]))==(date.month,date.day)


def telegram(channel):
    page = fetch("https://t.me/s/"+channel, raw=True) or ""
    out = []
    for part in page.split('data-post="')[1:]:
        stamp = re.search(r'datetime="([^"]+)', part)
        msg = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', part, re.S)
        if not stamp or not msg:
            continue
        try:
            posted=dt.datetime.fromisoformat(stamp[1])
            if not posted.tzinfo or posted>now:
                continue
            posted=posted.astimezone(NY)
        except ValueError:
            continue
        if str(posted.date()) == day:
            text=clean(msg[1])[:6000]
            if same_us_brief(text,day):
                out.append((text, channel, "https://t.me/"+part.split('"')[0], posted))
    return out


def keep_consistent_close(stock, prior):
    # Do not change an already posted close for the same session on cent-level
    # feed discrepancies. Keep the matching change and percentage together.
    a, b = stock.get("close"), prior.get("close")
    if a and b and abs(a-b)<=.020001 and prior.get("pct") is not None:
        for field in ("close","pct","chg"):
            if prior.get(field) is not None:
                stock[field]=prior[field]


def check_close(stock, q, day):
    """Finnhub timestamps before the bell must never erase a posted close."""
    try:
        stamp=dt.datetime.fromtimestamp(q["t"],NY)
        if str(stamp.date())!=day or stamp.hour!=closing_hour(stamp.date()) or stamp.minute or stamp>now:
            return
        c,h,l,p=(q[k] for k in ("c","h","l","pc"))
        if not (0<l<=c<=h and p>0 and all(math.isfinite(x) for x in (c,h,l,p))):
            return
    except (KeyError,ValueError,TypeError,OverflowError,OSError):
        return
    t=stock["t"]
    if stock.get("close"):
        if abs(c-stock["close"])<=.020001:
            return
        alternate,prices2=naver_close(t)
        if alternate==day and min(abs(prices2["close"]-x) for x in (c,stock["close"]))<=.020001:
            print(t, "closing price confirmed by Naver")
            stock.update(prices2)
            return
        prior=stock["close"]-(stock.get("chg") or 0)
        if abs(prior-p)>.020001 or stamp.second!=0:
            print("::warning::",t,"conflicting closing prices, awaiting verification")
            for k in ("close","low","high","chg","pct"):
                stock[k]=None
            return
        print(t, "using Finnhub closing print with matching previous close")
    stock.update(close=round(c,2),low=round(l,2),high=round(h,2),
                 chg=round(c-p,2),pct=round(100*(c/p-1),2))


def option_ratio(t, day, text):
    # OptionCharts can still show the preceding session after the bell.
    match=re.search(r"\("+re.escape(t)+r"\) options traded [\d.,]+[KMB]? contracts on "
                    r"([A-Za-z]{3} \d{1,2}, \d{4}), with a put[- /]call ratio of (\d+(?:\.\d+)?)",text,re.I)
    if match:
        try:
            if str(dt.datetime.strptime(match[1],"%b %d, %Y").date())==day:
                return float(match[2])
        except ValueError:
            pass
    return None


def collect(t):
    stock = dict(t=t, pc=None, event="", short="", why="", **prices[t])
    check_close(stock, fin("quote?symbol="+t) or {}, day)
    opt = clean(fetch("https://optioncharts.io/options/"+t, raw=True) or "")
    stock["pc"] = option_ratio(t, day, opt)
    earnings = fin(f"calendar/earnings?symbol={t}&from={day}&to={end}") or {}
    events=earnings.get("earningsCalendar") if isinstance(earnings,dict) else None
    dates = [e["date"] for e in events or [] if isinstance(e,dict) and e.get("symbol")==t
             and isinstance(e.get("date"),str) and day<=e["date"]<=end]
    if dates:
        stock["event"] = min(dates)[5:].replace("-","/")+" 실적 발표 예정"
    for e in calendar:
        if day<=e["d"]<=end and t in e.get("s","") and e.get("k")!="econ":
            stock["event"] = (e["d"][5:].replace("-","/")+" "+e["n"])[:20]
            break
    candidates = optional(t+" Korean feed",korean_feed,[],t,day,fetch)
    items = fin(f"company-news?symbol={t}&from={day}&to={now.date()}")
    for n in items if isinstance(items,list) else []:
        if (isinstance(n,dict) and type(n.get("datetime")) in (float,int) and n["datetime"]<=now.timestamp()
                and optional(t+" news date",date,None,n["datetime"])==day
                and all(isinstance(n.get(k),str) for k in ("headline","url"))):
            candidates.append((n["headline"],n.get("source"),n["url"],n.get("summary"),
                               dt.datetime.fromtimestamp(n["datetime"],NY).isoformat()))
    rss = fetch(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={t}&region=US&lang=en-US",raw=True)
    try:
        for n in ET.fromstring(rss or "").iter("item"):
            stamp=parsedate_to_datetime(n.findtext("pubDate"))
            if stamp.tzinfo and stamp<=now and date(stamp.timestamp())==day:
                candidates.append((n.findtext("title"),"Yahoo Finance",n.findtext("link"),
                                   n.findtext("description"),stamp.isoformat()))
    except (ET.ParseError,ValueError,TypeError,AttributeError,OverflowError,OSError):
        pass
    return stock, candidates


def fill_drivers(stocks, notes, packs):
    """Read the original feeds before headline translation, ranking or truncation."""
    gaps=[s for s in stocks if s.get("pct") and s.get("close")
          and (not ready(s) or s.get("whyKind")=="market")]
    if not gaps:
        return []
    cutoff=closing_hour(dt.date.fromisoformat(day))
    wanted={s["t"]:s["pct"] for s in gaps}
    found=optional("stock coverage",find_stories,{},wanted,day,now,cutoff,fetch)
    raw={s["t"]:items for s,items in packs}
    linked=[]
    for stock in gaps:
        t=stock["t"]
        stories=list(found.get(t,[]))
        for item in raw.get(t,[]):
            if len(item)!=5:
                continue
            title,source,url,summary,stamp=item
            if not (isinstance(title,str) and isinstance(url,str) and in_session(stamp,day,now,cutoff)):
                continue
            text=clean(summary) if isinstance(summary,str) else ""
            stories.append(Story(title,text[:1100],url,str(source or "뉴스")[:17],day))
        article=optional(t+" attribution",enrich,None,stock,notes,stories)
        if t=="GOOGL" and not ready(stock) and any(
                re.search(r"(?:구글|알파벳|GOOG)\s*\([+-]",text) for text,_ in notes):
            # Only consult the Class C quote if direct evidence is unavailable.
            # Its price and move never replace the widget's Class A quote.
            when,quote_c=optional("GOOG corroboration",quote_for,(None,{}),"GOOG")
            if when==day and quote_c.get("close"):
                optional("Alphabet attribution",enrich,None,stock,notes,[],quote_c.get("pct"))
        if article and headline(article["title"]):
            linked.append(article)
    return linked


def main():
    global day, end, calendar, prices
    print("Finnhub configured:",bool(key))
    calendar = optional("event calendar",calendar_events,[])
    with ThreadPoolExecutor(6) as pool:
        symbols = ["^GSPC","^IXIC"]+tickers
        quotes = dict(zip(symbols,pool.map(quote_for,symbols)))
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
        same=old.get("day")==day and os.getenv("PREVIEW")!="true"
        prices = {k:v if d==day else {} for k,(d,v) in quotes.items()}
        idx = [dict(name=n,close=prices[t].get("close"),pct=prices[t].get("pct")) for n,t in zip(["S&P500","나스닥"],symbols)]
        if same:
            for i,x in enumerate(idx):
                if x["close"] is None and i<len(old.get("idx",[])):
                    idx[i]=old["idx"][i]
        channels = ["ehdwl","hana_us_stock","insidertracking","d_ticker"]
        posts = [p for group in pool.map(lambda c:optional(c,telegram,[],c),channels) for p in group]
        packs = list(pool.map(pack_for,tickers))
    # Preserve the entire closing note, including tickers near the end. A weekly
    # outlook or the Korean market recap is not a US stock closing explanation.
    excluded=r"한국 증시 관련|주간 변화요인|주간 전망|개장 전 주요"
    cutoff=closing_hour(dt.date.fromisoformat(day))
    company_notes=[(v,u) for v,c,u,stamp in posts if c=="ehdwl" and stamp.hour>=cutoff
                   and not re.search(excluded,v[:60])]
    stamps={u:stamp.isoformat() for _,_,u,stamp in posts}
    posts=[(text,channel,url) for text,channel,url,_ in posts if not re.search(excluded,text[:60])]
    market_posts=[p[0] for p in posts if re.search(r"미 증시|미국 증시|특징 종목|미국장|뉴욕증시|나스닥",p[0])]
    market_posts.sort(key=lambda text: (not bool(re.search(r"미 증시|특징 종목",text[:40])), -len(text)))
    market_posts.extend(text for text,channel,url in posts if channel=="ehdwl"
                        and text not in market_posts and "한국 증시 관련" not in text)
    brief=market_posts[:6]
    sources=[url for text,channel,url in posts if text in brief]
    # Keep original Korean headlines for attribution. Machine-translated
    # titles are for the reading list only, not proof of a price catalyst.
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
                related.append((lead,channel,url,None,stamps[url]))
        candidates=sorted(related+items,key=lambda x:-priority(t,x[0] or ""))
        for title,src,url,*extra in candidates:
            if title and re.search(t+"|"+pattern,title,re.I) and url and canonical(url) and canonical(url) not in seen:
                if re.search(NOISE,title) or any(n["t"]==t and similar(t,title,n["title"]) for n in news):
                    continue
                seen.add(canonical(url))
                match=re.search(t+"|"+pattern,title,re.I)
                snippet=title[max(0,match.start()-35):match.start()+185] if len(title)>220 else title
                item=dict(t=t,title=snippet,src=(src or "뉴스")[:17],url=url)
                # A story published before the NY open may describe yesterday's
                # move. Keep it for reading, never as proof of today's close.
                item["driver_eligible"]=len(extra)>1 and in_session(extra[1],day,now,close_hour=None)
                if extra and isinstance(extra[0],str) and extra[0]:
                    summary=clean(extra[0])
                    summary=summary.removeprefix(title).strip()
                    if summary:
                        item["context"]=summary if len(summary)<=190 else summary[:190].rsplit(" ",1)[0]
                news.append(item)
            if sum(n["t"]==t for n in news)>=14:
                break
    raw = fin(f"calendar/economic?from={day}&to={day}") or {}
    econ=[]
    for e in (raw.get("economicCalendar") or []) if isinstance(raw,dict) else []:
        if (not isinstance(e,dict) or e.get("country")!="US" or not isinstance(e.get("event"),str)
                or not isinstance(e.get("actual"),(int,float))):
            continue
        a,b=e["actual"],e.get("estimate")
        if not isinstance(b,(int,float)):
            b=None
        def val(x):
            return "–" if x is None else str(x)+(e.get("unit") or "")
        econ.append(dict(name=e["event"],act=val(a),fc=val(b),prev=val(e.get("prev")),dir=0 if b is None else int(a>b)-int(a<b)))
    from economy import economic_rows, merge_releases, release_notice, DATED_LABELS
    try:
        free=economic_rows(day,fetch)
    except Exception as exc:
        print("Calendar error",type(exc).__name__)
        free=[]
    # An unrelated Finnhub reading must not hide missing dated releases.
    econ=free if any(x["act"]!="–" or x["name"] in DATED_LABELS for x in free) else (econ[:4] or free)
    print("Collected news:", {t:sum(x["t"]==t for x in news) for t in tickers})
    if same:
        posted={x["t"]:x for x in old.get("stocks",[])}
        for stock in stocks:
            prior=posted.get(stock["t"],{})
            keep_consistent_close(stock,prior)
            if not stock.get("close") and prior.get("close"):
                for field in ("close","low","high","pct","chg"):
                    stock[field]=prior.get(field)
    copy=optional("Korean analysis",analyze,None,fetch,day,stocks,idx,brief,news,company_notes=company_notes)
    if copy is None:
        from editor import anchored_sections
        mood=anchored_sections(brief,idx,stocks,[])
        mood["head"]="미국 증시 마감"
        titles=[""]*len(news)
    else:
        mood,titles=copy
    for s in stocks:
        articles=[n for n in news if n["t"]==s["t"] and headline(n["title"])]
        prior=posted.get(s["t"]) if same else None
        if copy is None or prior or not ready(s):
            apply_reason(s,company_notes,articles,prior)
    evidence=optional("additional coverage",fill_drivers,[],stocks,company_notes,packs)
    add_background(stocks,day,company_notes)
    # A verified article remains accessible in already-installed widgets, even
    # when its original question headline wasn't eligible for the reading list.
    previous_news=old.get("news",[]) if same else []
    urls={(s["t"],u) for s in stocks for u in (s.get("whySources") or [])}
    evidence.extend(n for n in previous_news+news if (n["t"],n["url"]) in urls and headline(n["title"]))
    news=translated_news(evidence+news,[n["title"] for n in evidence]+titles,previous_news)
    news=include_closing_notes(stocks,news,company_notes)
    if same and not complete_section(mood["sum"]) and old.get("mood",{}).get("head"):
        mood["head"]=old["mood"]["head"]
    for k in SECTIONS:
        if not complete_section(mood[k]) and same:
            previous_text=old.get("mood",{}).get(k,"")
            if complete_section(previous_text):
                mood[k]=previous_text
        mood[k]=supplement(k,mood[k],idx,stocks,news)
    result=all(complete_section(mood[k]) for k in SECTIONS)
    print("Market sections:",{k:len(mood[k].splitlines()) for k in SECTIONS},"Korean articles:",len(news))
    if os.getenv("PREVIEW")=="true":
        print("Market review:",mood)
        print("Prices and put/call:",[(s["t"],s.get("close"),s.get("pc")) for s in stocks])
        print("Unique links:",len({canonical(n["url"]) for n in news}))
        for s in stocks:
            print("Driver",s["t"],s["whyKind"],s["short"],s["why"],s["whySources"])
            print("Headlines",s["t"],[n["title"] for n in news if n["t"]==s["t"]])
    notices=[]
    if same:
        econ=merge_releases(old.get("econ",[]),econ)
        previous={x["t"]:x for x in old["stocks"]}
        for s in stocks:
            prior=previous.get(s["t"],{})
            if s["pc"] is None:
                s["pc"]=prior.get("pc")
            s["event"]=s["event"] or prior.get("event","")
    unknown=[s["t"] for s in stocks if not ready(s)]
    if unknown:
        notices.append("개별 등락 근거 부족 · "+", ".join(unknown))
        print("::warning::No verified closing driver for",unknown)
    if warning:=release_notice(econ):
        notices.append(warning)
    if any(x["close"] is None for x in idx):
        notices.append("일부 지수는 기기에서 조회")
    if not result:
        missing=[label for k,label in zip(SECTIONS,("개요","상승 요인","하락 요인"))
                 if not complete_section(mood[k])]
        notices.append("시황 보완 필요 · "+", ".join(missing))
        print("::warning::Short market sections:",missing,"publishing verified data for retry")
    if any(not s.get("close") for s in stocks):
        notices.append("일부 종가는 기기에서 조회")
    if len(news)<20:
        notices.append(f"확인된 뉴스 {len(news)}건")
    if not key:
        notices.append("Finnhub 키 미등록")
    if any(s["pc"] is None for s in stocks):
        notices.append("일부 풋/콜 미제공")
    report=dict(day=day,at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),idx=idx,stocks=stocks,
                mood=mood,marketSources=sources,econ=econ,news=news,notice=" · ".join(notices))
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(day,report["notice"],"Validated market text:",result)


if __name__ == "__main__":
    main()
