"""Check destination stop-time gaps that a two-arrival movement test cannot see.

Run on one or more public MBTA LAMP subway-on-time-performance-v1 files.
The ordering proxy and filters are deliberately explicit. A run of null
stop proxies does not establish whether trains did or did not stop.
"""
from __future__ import annotations
from pathlib import Path
from itertools import groupby
from collections import Counter,defaultdict
import json,csv,gzip,hashlib,argparse
from replay import reader,ROOT
from monitor import path_date,stats

KEYS=("route_id","direction_id","stop_id","parent_station")
MODES=("all","move","interior")
FIELDS=("service_date","scope",*KEYS,"n","null_stop","longest","day95","streak",
        "first_trip","first_proxy_boston","threshold_trip","threshold_proxy_boston")
QUERY="""
WITH original AS (
  SELECT route_id,direction_id,trip_id,stop_id,parent_station,stop_timestamp,move_timestamp,
         stop_sequence,vehicle_id,file_row_number,
         count(*) OVER(PARTITION BY route_id,direction_id,trip_id,stop_sequence) AS multiplicity
  FROM read_parquet(?,file_row_number=true)
), neighbours AS (
  SELECT *,
         lag(stop_sequence) OVER win AS prev_seq,lead(stop_sequence) OVER win AS next_seq,
         lag(vehicle_id) OVER win AS prev_v,lead(vehicle_id) OVER win AS next_v,
         lag(multiplicity) OVER win AS prev_n,lead(multiplicity) OVER win AS next_n,
         lag(stop_timestamp) OVER win AS prev_time,lead(stop_timestamp) OVER win AS next_time
  FROM original
  WINDOW win AS (PARTITION BY route_id,direction_id,trip_id ORDER BY stop_sequence,stop_id,file_row_number)
)
SELECT route_id,direction_id,stop_id,parent_station,coalesce(move_timestamp,stop_timestamp) AS clock,
       trip_id,stop_timestamp IS NULL AS missing,move_timestamp IS NOT NULL AS has_move,
       coalesce(prev_n=1 AND multiplicity=1 AND next_n=1 AND trip_id<>'' AND
                prev_seq+10=stop_sequence AND stop_sequence+10=next_seq AND
                prev_v=vehicle_id AND vehicle_id=next_v AND vehicle_id<>'' AND
                next_time-prev_time BETWEEN 1 AND 1200 AND move_timestamp BETWEEN prev_time AND next_time,
                false) AS interior
FROM neighbours
ORDER BY 1,2,3,4,5,6,stop_sequence,vehicle_id,file_row_number
"""


def daily(c,path):
    n,lo,hi,missing=c.execute("""SELECT count(*),min(service_date),max(service_date),
        count(*) FILTER (WHERE service_date IS NULL OR (move_timestamp IS NULL AND stop_timestamp IS NULL))
        FROM read_parquet(?)""",[str(path)]).fetchone()
    if lo!=hi or missing:raise ValueError("Expected one day and at least one clock per row: "+str(path))
    day=path_date(path,lo)
    if not n:return day,n,[]
    return day,n,c.execute(QUERY,[str(path)]).fetchall()


def evaluate(rows,threshold):
    for k,block in groupby(rows,key=lambda r:r[:4]):
        data=[[],[],[]]
        for *_,stamp,trip,missing,has_move,inside in block:
            v=(stamp,trip,missing)
            data[0].append(v)
            if has_move:data[1].append(v)
            if inside:data[2].append(v)
        for scope,observations in zip(MODES,data):
            if observations:yield k,scope,stats(observations,threshold)


def inputs(cache):
    for name in ("prehistory.csv","manifest.csv"):
        with (ROOT/"data"/name).open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                p=cache/row["file_url"].split("/")[-1]
                if hashlib.sha256(p.read_bytes()).hexdigest()!=row["sha256"]:raise ValueError("Version mismatch: "+p.name)
                yield p


def verify(out,reference):
    for name in ("stop_alerts.csv","stop_monitor.json","stop_days.csv.gz"):
        def digest(p):
            opener=gzip.open if p.suffix==".gz" else open
            with opener(p,"rt",encoding="utf8",newline=None) as f:
                h=hashlib.sha256()
                for part in iter(lambda:f.read(1048576),""):h.update(part.encode("utf8"))
            return h.hexdigest()
        if digest(out/name)!=digest(reference/name):raise ValueError(name)
    print("All three stop-monitor files match.")


def run(paths,threshold=20,out=None):
    c=reader()
    alerts=[];dates={};counts=defaultdict(Counter);limits=defaultdict(Counter)
    if out is not None:
        out.mkdir(parents=True,exist_ok=False)
        stream=gzip.open(out/"stop_days.csv.gz","xt",encoding="utf8",newline="",compresslevel=2)
        w=csv.writer(stream,lineterminator="\n");w.writerow(FIELDS[:9])
    try:
        for i,p in enumerate(paths):
            day,n,records=daily(c,p)
            if day in dates:raise ValueError("Duplicate service date "+day)
            dates[day]=n
            for k,mode,res in evaluate(records,threshold):
                m,b,length,day95,streak=res[:5]
                counts[mode].update(rows=m,missing=b,station_days=1)
                if out is not None:w.writerow((day,mode,*k,m,b,length))
                if day95 or streak:alerts.append(dict(zip(FIELDS,(day,mode,*k,*res))))
                for level in sorted({10,20,30,50,threshold}):
                    l=limits[mode,level]
                    l["qualified"]+=int(m>=level)
                    l["day95"]+=int(m>=level and b*100>=m*95)
                    l["streak"]+=int(length>=level)
                    l["both"]+=int(length>=level and b*100>=m*95)
            del records
            if (i+1)%40==0:print("Checked",i+1,"dates",flush=True)
    finally:
        c.close()
        if out is not None:stream.close()
    if sum(dates.values())!=counts["all"]["rows"]:raise ValueError("Count mismatch")
    report={"files":len(dates),"empty_files":[day for day,n in sorted(dates.items()) if not n],
            "threshold":threshold,"counts":dict(counts),
            "sensitivity":[dict(scope=scope,level=level,**values) for (scope,level),values in sorted(limits.items())]}
    alerts.sort(key=lambda r:(r["service_date"],r["scope"],r["route_id"],r["direction_id"],r["stop_id"]))
    if out is not None:
        with (out/"stop_alerts.csv").open("x",encoding="utf8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=FIELDS,lineterminator="\n")
            w.writeheader();w.writerows(alerts)
        (out/"stop_monitor.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    return report,alerts


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--files",type=Path,nargs="+",help="One public Parquet per service day")
    source.add_argument("--cache",type=Path,help="All 363 original files listed in the two manifests")
    p.add_argument("--threshold",type=int,default=20)
    p.add_argument("--output",type=Path,help="Fresh destination for daily figures, alerts and sensitivity counts")
    p.add_argument("--compare",action="store_true",help="Check all full-year reports against archived results")
    a=p.parse_args()
    if a.threshold<1:p.error("The threshold must be positive")
    if a.compare and (not a.output or not a.cache or a.threshold!=20):p.error("--compare requires --cache, --output and threshold 20")
    r,events=run(a.files if a.files else inputs(a.cache),a.threshold,a.output)
    if a.compare:verify(a.output,ROOT/"data"/"stops")
    if a.output:print("Computed",len(events),"results across three scopes. See",a.output)
    else:
        print(json.dumps(r,indent=2))
        for e in events:print(json.dumps(e))

