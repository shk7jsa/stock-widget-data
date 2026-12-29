"""Run the collector in isolation. A crashed/timed-out attempt cannot damage main."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

from report_store import GOOD, LIVE, full, read, save, validate
from session import NY


def near_deadline(now):
    # 07:00 Seoul is 22:00 UTC even when US daylight saving changes.
    utc=now.astimezone(dt.timezone.utc)
    return utc.hour==21 and utc.minute>=53


def superseded(day, original):
    """An earlier checkout may finish collecting after a correction on main."""
    if os.getenv("GITHUB_ACTIONS")!="true" or os.getenv("PREVIEW")=="true":
        return False
    repo=os.getenv("GITHUB_REPOSITORY","")
    if repo!="shk7jsa/stock-widget-data":
        return False
    url=f"https://api.github.com/repos/{repo}/contents/dashboard.json?ref=main"
    try:
        req=Request(url,headers={"Accept":"application/vnd.github.raw+json","Cache-Control":"no-cache"})
        with urlopen(req,timeout=5) as response:
            remote=validate(json.load(response))
        return (remote!=original and (remote["day"]>day or
                (remote["day"]==day and full(remote))))
    except (ValueError,KeyError,AttributeError,OSError,TypeError,OverflowError):
        # A transient error must not prevent publication. Git's fast-forward
        # and rebase checks still guard the final push.
        print("::warning::Could not check main before publication")
        return False


def collect(task, path, fast):
    program="build_data.py" if task=="build" else "refresh_economy.py"
    env=dict(os.environ, DASHBOARD_TARGET=str(path), DASHBOARD_FAST="1" if fast else "0")
    limit=120 if task=="economy" else (165 if fast else 400)
    subprocess.run([sys.executable,"-u",str(Path(__file__).with_name(program))],
                   timeout=limit,check=True,env=env)


def run(task, live=LIVE, backup=GOOD):
    original,good=read(live),read(backup)
    prior=max((r for r in (original,good) if r),key=lambda r:(r["day"],r["at"]),default=None)
    scheduled=os.getenv("GITHUB_EVENT_NAME")=="schedule"
    expected=str(dt.datetime.now(NY).date()) if scheduled else None
    for attempt in range(2):
        with tempfile.TemporaryDirectory() as folder:
            stage=Path(folder)/"report.json"
            if prior:
                save(stage,prior)
            try:
                print("Collecting",task,"attempt",attempt+1,flush=True)
                fast=bool(attempt) or (scheduled and near_deadline(dt.datetime.now(dt.timezone.utc)))
                collect(task,stage,fast)
                data=read(stage)
                if not data or (prior and data["day"]<prior["day"]):
                    raise ValueError("invalid or older report")
                if expected and data["day"]!=expected:
                    raise ValueError("missing latest session")
                if scheduled and superseded(data["day"],original):
                    # Leave the original checkout untouched. The publish step
                    # will see an empty diff and cannot overwrite the correction.
                    print("Newer or complete report already on main. Skipping stale publication.")
                    return
                if data==prior and task=="build":
                    raise ValueError("collector returned no new report")
                if prior and prior["day"]==data["day"] and full(prior) and not full(data):
                    raise ValueError("refusing to downgrade a complete session")
                if full(data):
                    save(backup,data)
                else:
                    print("::warning::Partial report. Next schedule will recheck missing fields.")
                save(live,data)
                print("Checked",data["day"],"at",data["at"],"complete:",full(data))
                return
            except (subprocess.SubprocessError,ValueError,OSError) as exc:
                print("::warning::Attempt",attempt+1,"failed:",str(exc)[:180],flush=True)
        if not attempt:
            time.sleep(6)
    # Never relabel a previous close as today's data or turn failed refreshes green.
    if prior and prior!=original:
        save(live,prior)
        print("::warning::Restored the last verified report from",prior["day"])
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"],"a") as output:
                print("restored=true",file=output)
            return
    raise SystemExit("Refresh unavailable after retry. Previous snapshot retained.")


if __name__=="__main__":
    run(sys.argv[1])
