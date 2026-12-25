"""Check the public widget contract before replacing any published snapshot."""
import datetime as dt
import json
import math
from pathlib import Path
from editor import complete_report
from drivers import ready, RECAP
from newsroom import canonical

LIVE = Path("dashboard.json")
GOOD = Path("dashboard.last-good.json")
TICKERS = ["GOOGL", "AMZN", "NVDA", "SPCX"]


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def validate(data):
    day = dt.date.fromisoformat(data["day"])
    at = dt.datetime.fromisoformat(data["at"])
    now = dt.datetime.now(dt.timezone.utc)
    if not at.tzinfo or day > at.date() or at > now + dt.timedelta(minutes=1):
        raise ValueError("invalid report timestamp")
    stocks, idx = data["stocks"], data["idx"]
    if [s["t"] for s in stocks] != TICKERS or len(idx) != 2:
        raise ValueError("invalid symbol list")
    for stock in stocks:
        if RECAP.search(str(stock.get("why",""))) or RECAP.search(str(stock.get("short",""))):
            raise ValueError("missing catalyst: price recap in explanation")
    for q in idx + stocks:
        for field in ("close", "low", "high", "pct", "chg", "pc"):
            if q.get(field) is not None and not number(q[field]):
                raise ValueError("invalid "+field)
        if q.get("close") is not None and q["close"] <= 0:
            raise ValueError("invalid price")
        if q.get("pc") is not None and q["pc"] < 0:
            raise ValueError("invalid option ratio")
        if all(number(q.get(k)) for k in ("close","low","high")):
            if not 0 < q["low"] <= q["close"] <= q["high"]:
                raise ValueError("inconsistent price range")
    if sum(number(x.get("close")) for x in idx+stocks)<2:
        raise ValueError("no confirmed prices")
    if not all(isinstance(data["mood"].get(k),str) for k in ("head","sum","up","down")):
        raise ValueError("invalid market copy")
    if not isinstance(data["econ"],list) or not all(isinstance(e.get("name"),str) for e in data["econ"]):
        raise ValueError("invalid calendar")
    links=[canonical(n["url"]) for n in data["news"]]
    if not all(links) or len(set(links))!=len(links) or any(
            n["t"] not in TICKERS or not isinstance(n.get("title"),str) for n in data["news"]):
        raise ValueError("invalid news")
    return data


def read(path):
    try:
        return validate(json.loads(path.read_text()))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return None


def market_complete(data):
    return bool(data and len(data.get("idx",[]))==2 and len(data.get("stocks",[]))==4
                and complete_report(data) and data["mood"].get("head")
                and all(number(i.get("close")) and number(i.get("pct")) for i in data["idx"])
                and all(ready(s) and
                        all(number(s.get(k)) for k in ("close","low","high","pct","chg","pc"))
                        for s in data["stocks"]))


def full(data):
    return bool(market_complete(data) and data.get("econ")
                and all(e.get("act") not in (None,"","–","-") for e in data["econ"]))


def save(path, data):
    validate(data)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)
