"""Update a published session without losing previously verified releases."""
import datetime as dt
import json
from build_data import fetch, target
from economy import economic_rows, merge_releases, release_notice

def update(report,fresh):
    rows=merge_releases(report.get("econ",[]),fresh)
    if not fresh or rows==report.get("econ"):
        return False
    report["econ"]=rows
    report["at"]=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    remove={"경제지표 미수신","발표치 미수신","Forex Factory 일정 기준","일부 경제지표 발표치 미수신"}
    notices=[x for x in report.get("notice","").split(" · ") if x and x not in remove]
    if warning:=release_notice(rows):
        notices.append(warning)
    report["notice"]=" · ".join(notices)
    return True


if __name__=="__main__":
    report=json.loads(target.read_text())
    fresh=economic_rows(report["day"],fetch)
    if not fresh:
        print("::warning::No releases returned. Keeping the current calendar.")
    elif update(report,fresh):
        target.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
