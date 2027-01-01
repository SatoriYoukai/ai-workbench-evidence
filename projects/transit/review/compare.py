"""Compare independent outputs against primary tables without assuming row order."""
from collections import Counter
from pathlib import Path
import csv,gzip,json

ROOT=Path(__file__).resolve().parents[1]
CHECKS=ROOT/"review"/"checks"


def compare_routes():
    def counter(path,columns=None):
        with gzip.open(path,"rt",encoding="utf-8",newline="") as f:
            rows=csv.DictReader(f)
            fields=columns or rows.fieldnames
            return Counter(tuple(r[k] for k in fields) for r in rows),fields
    audit,fields=counter(CHECKS/"independent_routes.csv.gz")
    main,_=counter(ROOT/"data"/"interval"/"transfer_bounds.csv.gz",fields)
    mismatched={"main_only":(main-audit).total(),"independent_only":(audit-main).total()}
    summary={"primary_rows":main.total(),"independent_rows":audit.total(),"fields":fields,
             "compared_endpoints":6*main.total(),"disagreements":mismatched}
    if any(mismatched.values()):
        print("MAIN ONLY",list((main-audit).items())[:10])
        print("INDEPENDENT ONLY",list((audit-main).items())[:10])
    print(json.dumps(summary,indent=2))
    (CHECKS/"routes_verification.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    if any(mismatched.values()):raise AssertionError(mismatched)


if __name__=="__main__":compare_routes()

