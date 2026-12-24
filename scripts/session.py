"""Gate UTC schedules at the New York close, including DST changes."""
import datetime as dt
import os
from report_store import LIVE, read
from zoneinfo import ZoneInfo
from editor import complete_report

NY = ZoneInfo("America/New_York")


def good_friday(year):
    # Gregorian Easter date (Meeus/Jones/Butcher), minus two days.
    a=year%19
    b,c=divmod(year,100)
    d,e=divmod(b,4)
    f=(b+8)//25
    g=(b-f+1)//3
    h=(19*a+b-d-g+15)%30
    i,k=divmod(c,4)
    l=(32+2*e+2*i-h-k)%7
    m=(a+11*h+22*l)//451
    month,offset=divmod(h+l-7*m+114,31)
    return dt.date(year,month,offset+1)-dt.timedelta(days=2)


def trading_day(day):
    y=day.year
    def observed(m,d):
        actual=dt.date(y,m,d)
        return actual+dt.timedelta(days={5:-1,6:1}.get(actual.weekday(),0))
    if day.weekday()>=5:
        return False
    if day in (observed(1,1),observed(6,19),observed(7,4),observed(12,25),good_friday(y)):
        return False
    if day.weekday()==0:
        if (day.month in (1,2) and 15<=day.day<=21 or day.month==5 and day.day>=25
                or day.month==9 and day.day<=7):
            return False
    return not (day.weekday()==3 and day.month==11 and 22<=day.day<=28)


def plan(now, report, scheduled=True):
    if not scheduled:
        return "build"
    local=now.astimezone(NY)
    if local.hour<16 or not trading_day(local.date()):
        return "skip"
    if report.get("day")!=local.date().isoformat():
        return "build"
    stocks=report.get("stocks",[])
    idx=report.get("idx",[])
    if (not complete_report(report) or len(stocks)!=4 or len(idx)!=2
            or any(i.get("close") is None or i.get("pct") is None for i in idx)
            or any(s.get("close") is None or s.get("pc") is None
                   or not s.get("why") or not s.get("short") for s in stocks)):
        return "build"
    if not report.get("econ") or any(e.get("act") in (None,"","–") for e in report["econ"]):
        return "economy"
    return "skip"


if __name__=="__main__":
    report=read(LIVE) or {}
    task=plan(dt.datetime.now(NY),report,os.environ.get("GITHUB_EVENT_NAME")=="schedule")
    if report and os.environ.get("ECONOMY_ONLY")=="true":
        task="economy"
    print("Dashboard task:",task)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        print("task="+task,file=f)
