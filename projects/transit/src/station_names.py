"""Freeze names only for IDs present in a raw stop audit. No name changes allowed."""
from pathlib import Path
import csv,hashlib,sys,json
from replay import reader

if __name__=="__main__":
    stops,raw,out=map(Path,sys.argv[1:4])
    c=reader()
    base="https://performancedata.mbta.com/lamp/gtfs_archive/2026/stops.parquet"
    with raw.open(encoding="utf8") as f:ids={r["stop_id"] for r in csv.DictReader(f)}
    q="SELECT stop_id, min(stop_name), count(DISTINCT stop_name) FROM read_parquet(?) GROUP BY 1 ORDER BY 1"
    rows=[(i,name,k) for i,name,k in c.execute(q,[str(stops)]).fetchall() if i in ids]
    assert len(rows)==len(ids) and all(k==1 for i,name,k in rows)
    out.mkdir(exist_ok=True,parents=True)
    filename=out/"station_names.csv"
    with filename.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(("stop_id","name"))
        w.writerows((i,name) for i,name,k in rows)
    info={"source":base,"source_sha256":hashlib.sha256(stops.read_bytes()).hexdigest(),
          "rows":len(ids),"sha256":hashlib.sha256(filename.read_bytes()).hexdigest()}
    (out/"station_names.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf8")
    print(info)

