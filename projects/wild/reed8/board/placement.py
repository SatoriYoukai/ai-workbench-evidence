#!/usr/bin/env python3
"""Audit nextpnr's placements, utilization and synchronous timing. Build an offline viewer."""
import argparse
from collections import Counter
import json
from hashlib import sha256
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def require(ok, problem):
    if not ok:
        raise SystemExit(problem)

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def collect(work):
    def load(filename):
        return json.loads((work/filename).read_bytes())
    design=load("routed.json")["modules"]["top"]
    report=load("route.json")
    build=load("build.json")
    require(build["resources"]==report["utilization"] and build["clock_MHz"]==report["fmax"],
            "The build summary and route report do not belong together")
    require(digest(work/"reed8.bin")==build["bitstream_sha256"],"Bitstream provenance mismatch")
    require(int(design["settings"]["route"],2)==1,"Input has no completed routing step")
    cells=[]
    used=set()
    positions={}
    types=Counter()
    for name,v in design["cells"].items():
        pos=v["attributes"]["NEXTPNR_BEL"]
        m=re.fullmatch(r"X(\d+)/Y(\d+)/(.+)",pos)
        require(pos not in used and m,f"Duplicate or malformed BEL {pos}")
        x,y,bel=int(m[1]),int(m[2]),m[3]
        require(0<=x<=25 and 0<=y<=31,f"Unexpected UP5K tile {pos}")
        used.add(pos)
        positions[name]=[x,y]
        kind=v["type"]
        types[kind]+=1
        cells.append([x,y,bel,kind,name])
    expected={k:r["used"] for k,r in report["utilization"].items() if r["used"]}
    require(dict(types)==expected,f"Resource totals disagree: {types!r}, {expected!r}")
    clocks=report["fmax"]
    require(len(clocks)==1,"Expected a single clock")
    clock=next(iter(clocks))
    freq=clocks[clock]
    paths=[p for p in report["critical_paths"]
           if p["from"]==p["to"]=="posedge "+clock]
    require(len(paths)==1,"Ambiguous or missing synchronous critical path")
    detail=paths[0]["path"]
    totals=Counter()
    for arc in detail:
        for key in ["from","to"]:
            node=arc[key]
            require(positions[node["cell"]]==node["loc"],"Path location mismatch")
        totals[arc["type"]]+=arc["delay"]
    delay=sum(totals.values())
    require(abs(1000.0/freq["achieved"]-delay)<0.01,"Clock estimate does not agree with path")
    period=1000.0/freq["constraint"]
    require(period>=delay and freq["constraint"]==12,"12 MHz timing failed")
    metadata={
        "placement_counts":dict(types),"unique_sites":len(used),
        "clock_net":clock,"constraint_MHz":freq["constraint"],
        "estimated_fmax_MHz":round(freq["achieved"],4),
        "synchronous_delay_ns":round(delay,4),
        "period_ns":round(period,4),"estimated_slack_ns":round(period-delay,4),
        "components_ns":{k:round(v,4) for k,v in totals.items()},
        "seed":build["seed"],"bitstream_sha256":build["bitstream_sha256"],
        "route_report_sha256":digest(work/"route.json"),
        "routed_design_sha256":digest(work/"routed.json"),
    }
    return {"sites":cells,"critical":detail,"usage":report["utilization"],"metadata":metadata}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,default=ROOT/"build")
    p.add_argument("--out",type=Path,default=ROOT/"lab"/"placement.html")
    args=p.parse_args()
    model=collect(args.work)
    page=(HERE/"placement.html.in").read_text(encoding="utf-8")
    data=json.dumps(model,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c")
    if page.count("__REPORT__")!=1:
        raise SystemExit("Missing template slot")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_bytes(page.replace("__REPORT__",data).encode())
    summary=json.dumps(model["metadata"],sort_keys=True,indent=2)+"\n"
    (args.work/"placement.json").write_bytes(summary.encode())
    print(summary)

if __name__=="__main__":
    main()
