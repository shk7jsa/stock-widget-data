"""Run the collector in isolation. A crashed/timed-out attempt cannot damage main."""
import datetime as dt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from report_store import GOOD, LIVE, full, read, save
from session import NY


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
                collect(task,stage,bool(attempt))
                data=read(stage)
                if not data or (prior and data["day"]<prior["day"]):
                    raise ValueError("invalid or older report")
                if expected and data["day"]!=expected:
                    raise ValueError("missing latest session")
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
