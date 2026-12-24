"""Gate UTC schedules at the New York close, including DST changes."""
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo
from editor import complete_report

NY = ZoneInfo("America/New_York")


def plan(now, report, scheduled=True):
    if not scheduled:
        return "build"
    local=now.astimezone(NY)
    if local.weekday()>=5 or local.hour<16:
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
    path=Path("dashboard.json")
    report=json.loads(path.read_text()) if path.exists() else {}
    task=plan(dt.datetime.now(NY),report,os.environ.get("GITHUB_EVENT_NAME")=="schedule")
    if os.environ.get("ECONOMY_ONLY")=="true":
        task="economy"
    print("Dashboard task:",task)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        print("task="+task,file=f)
