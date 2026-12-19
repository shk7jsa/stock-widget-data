from build_data import fetch, target, json
from economy import economic_rows

report=json.loads(target.read_text())
rows=economic_rows(report["day"],fetch)
if rows and sum(e["act"]!="–" for e in rows)<sum(e["act"]!="–" for e in report.get("econ",[])):
    print("::warning::Only partial data available. Keeping verified releases.")
    raise SystemExit(0)
if not rows or len(rows)<len(report.get("econ",[])):
    raise SystemExit("Incomplete data. Keeping existing releases.")
report["econ"]=rows
report["notice"]=" · ".join(x for x in report.get("notice","").split(" · ") if x!="경제지표 미수신" and not (x=="발표치 미수신" and any(e["act"]!="–" for e in rows))).replace("시황, 일정, 경제지표와 뉴스","시황, 일정과 뉴스")
target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
