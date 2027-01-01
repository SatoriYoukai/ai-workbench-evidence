"""Generate the standalone daily monitor, using only pinned aggregate files."""
from pathlib import Path
from datetime import date,timedelta
import csv,gzip,json,hashlib,argparse
from replay import ROOT

START=date(2026,1,1)
END=date(2026,12,30)
DATES=[(START+timedelta(days=k)).isoformat() for k in range((END-START).days+1)]
DINDEX=dict(zip(DATES,range(len(DATES))))


def read(path):
    mode=gzip.open if path.suffix==".gz" else open
    with mode(path,"rt",encoding="utf-8",newline="") as f:
        yield from csv.DictReader(f)


def pack(folder):
    source=ROOT/"data"
    names=source/"station_names.csv"
    assert hashlib.sha256(names.read_bytes()).hexdigest()==json.loads((source/"station_names.json").read_text())["sha256"]
    lookup={r["stop_id"]:r["name"] for r in read(names)}
    report=json.loads((folder/"monitor.json").read_text())
    known={r["service_date"] for m in ("manifest.csv","prehistory.csv") for r in read(source/m)}
    states=[-1 if d not in known else int(d not in report["empty_files"]) for d in DATES]
    raw={};pairs={}
    for r in read(folder/"raw_station_days.csv.gz"):
        k="|".join([r["route_id"],str(int(r["direction_id"]=="True")),r["stop_id"]])
        d=DINDEX[r["date"]]
        day=[int(r[key]) for key in ("n","null_stop","null_move","first_rows")]
        assert states[d]==1 and r["stop_id"] in lookup
        assert d not in raw.setdefault(k,{})
        raw[k][d]=day
    for r in read(folder/"pair_days.csv.gz"):
        base="|".join([r["route_id"],str(int(r["direction_id"]=="True"))])
        k=base+"|"+r["prev_id"]+"|"+r["stop_id"]
        d=DINDEX[r["service_date"]]
        n,m,l=[int(r[key]) for key in ("eligible","missing","longest")]
        assert states[d]==1 and d in raw[base+"|"+r["prev_id"]] and d in raw[base+"|"+r["stop_id"]]
        assert d not in pairs.setdefault(k,{}) and 0<=l<=m<=n
        pairs[k][d]=[n,m,l]
    assert sum(r[0] for p in pairs.values() for r in p.values())==sum(v["eligible"] for v in report["totals"].values())
    assert sum(r[0] for p in raw.values() for r in p.values())==sum(v["raw_rows"] for v in report["totals"].values())
    return dict(dates=DATES,state=states,names=lookup,raw=raw,pairs=pairs,
                flags=list(read(folder/"alerts.csv")))


def render(folder,path):
    d=pack(folder)
    payload=json.dumps(d,ensure_ascii=False,separators=(",",":"),sort_keys=True).replace("<",r"\u003c")
    src=ROOT/"src"
    html=(src/"network.html").read_text(encoding="utf-8-sig")
    html=html.replace("/*__APP__*/",(src/"network.js").read_text(encoding="utf-8-sig"))
    path.write_text(html.replace("/*__DATA__*/",payload),encoding="utf8")
    print(len(d["pairs"]),"pair keys",len(d["raw"]),"station keys",path.stat().st_size,"bytes")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,default=ROOT/"data"/"monitor")
    p.add_argument("--output",type=Path,default=ROOT/"Network-audit.html")
    a=p.parse_args()
    render(a.folder,a.output)

