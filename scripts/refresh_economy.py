"""Update a published session without losing previously verified releases."""
import json
from build_data import fetch, target
from economy import economic_rows, merge_releases

report=json.loads(target.read_text())
fresh=economic_rows(report["day"],fetch)
if not fresh:
    print("::warning::No releases returned. Keeping the current calendar.")
else:
    rows=merge_releases(report.get("econ",[]),fresh)
    if rows!=report.get("econ"):
        report["econ"]=rows
        remove={"경제지표 미수신"}
        if any(e.get("act") not in ("–","",None) for e in rows):
            remove.update(("발표치 미수신","Forex Factory 일정 기준"))
        report["notice"]=" · ".join(x for x in report.get("notice","").split(" · ") if x not in remove)
        target.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
