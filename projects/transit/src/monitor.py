"""Scan one or many local MBTA LAMP subway-on-time-performance-v1 Parquet dates.

Example: python src/monitor.py --files 2026-08-13-subway-on-time-performance-v1.parquet
No network access. A detected run describes the order of records within a
service day. It is not the wall clock of publication or a service prediction.
"""
from __future__ import annotations
from pathlib import Path
from collections import Counter,defaultdict
from itertools import groupby
from datetime import datetime,date
import csv,json,argparse,gzip
from network_audit import PAIR_CTE
from replay import TZ,reader,ROOT


KEYS=("route_id","direction_id","prev_id","stop_id","prev_station","parent_station")
FIELDS=("service_date",*KEYS,"eligible","missing","longest","day95","streak",
        "first_trip","first_b_stop_boston","threshold_trip","threshold_b_stop_boston")
QUERY=PAIR_CTE+"""
 SELECT route_id,direction_id,prev_id,stop_id,prev_station,parent_station,
        stop_timestamp,trip_id,missing
 FROM pairs WHERE eligible
 ORDER BY 1,2,3,4,5,6,7,8
"""


def stats(records,threshold):
    """Require a consecutive run of nulls and reset on every present value."""
    n=missing=longest=current=0
    start=hit=None
    for *_,stamp,trip,empty in records:
        n+=1
        if empty:
            missing+=1
            current+=1
            if current==1 and hit is None:start=(trip,stamp)
            if current==threshold and hit is None:hit=(trip,stamp)
            longest=max(current,longest)
        else:current=0
    def event(ev):
        if not hit:return ("","")
        return (ev[0],datetime.fromtimestamp(ev[1],tz=TZ).isoformat())
    return n,missing,longest,int(n>=threshold and missing*100>=95*n),int(longest>=threshold),*event(start),*event(hit)


def path_date(path,opened):
    if opened is None:
        # MBTA blank exports contain no row from which to recover the service day.
        try:return date.fromisoformat(path.name[:10]).isoformat()
        except ValueError:raise ValueError("Use the official YYYY-MM-DD filename for an empty export")
    return datetime.strptime(str(opened),"%Y%m%d").date().isoformat()


def run(paths,threshold=20,out=None):
    c=reader()
    flags=[];dates={};sensitivity=defaultdict(Counter);counts=defaultdict(Counter)
    stream=None
    if out is not None:
        out.mkdir(exist_ok=True,parents=True)
        stream=gzip.open(out/"pair_days.csv.gz","xt",encoding="utf-8",newline="",compresslevel=3)
        writer=csv.writer(stream,lineterminator="\n")
        writer.writerow(FIELDS[:10])
    for idx,path in enumerate(paths):
        total,lo,hi=c.execute("SELECT COUNT(*),min(service_date),max(service_date) FROM read_parquet(?)",
                              [str(path)]).fetchone()
        if lo!=hi or (total>0 and lo is None):raise ValueError("Not one service date: "+str(path))
        day=path_date(path,lo)
        if day in dates:raise ValueError("Duplicate service date "+day)
        dates[day]=total
        win=day[:4]+("_H1" if day[5:7]<"07" else "_H2")
        counts[win]["days"]+=1
        counts[win]["raw_rows"]+=total
        counts[win]["empty_files"]+=int(total==0)
        if total:
            records=c.execute(QUERY,[str(path)]).fetchall()
            for key,group in groupby(records,lambda r:r[:6]):
                r=stats(group,threshold)
                n,m,length,dayflag,streak=r[:5]
                if stream is not None:writer.writerow((day,*key,n,m,length))
                counts[win]["eligible"]+=n
                counts[win]["missing"]+=m
                if dayflag or streak:
                    row=dict(zip(FIELDS,(day,*key,*r)))
                    flags.append(row)
                for limit in sorted({10,20,30,50,threshold}):
                    counter=sensitivity[(win,limit)]
                    counter["days_and_pairs"]+=1
                    counter["qualified"]+=int(n>=limit)
                    counter["streak"]+=int(length>=limit)
                    counter["day95"]+=int(n>=limit and 100*m>=95*n)
                    counter["both"]+=int(length>=limit and 100*m>=95*n)
            del records
        if (idx+1)%50==0:print(f"Scanned {idx+1} daily exports",flush=True)
    c.close()
    if stream is not None:stream.close()
    flags.sort(key=lambda r:(r["service_date"],r["route_id"],r["prev_id"],r["stop_id"]))
    result={"files":len(dates),"threshold":threshold,"empty_files":[d for d in sorted(dates) if not dates[d]],
            "totals":dict(counts),"sensitivity":[dict(period=p,min_rows=n,**v) for (p,n),v in sorted(sensitivity.items())],
            "flagged_pair_days":len(flags)}
    if out is not None:
        out.mkdir(exist_ok=True,parents=True)
        with (out/"alerts.csv").open("x",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=FIELDS,lineterminator="\n");w.writeheader();w.writerows(flags)
        with (out/"monitor.json").open("x",encoding="utf-8") as f:
            f.write(json.dumps(result,indent=2)+"\n")
    return result,flags


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--files",nargs="+",type=Path,help="Local daily Parquet exports")
    group.add_argument("--cache",type=Path,help="Root containing all project manifest files")
    p.add_argument("--threshold",type=int,default=20,help="Run length and minimum daily sample, default 20")
    p.add_argument("--output",type=Path,help="New results directory, omit for stdout only")
    a=p.parse_args()
    if a.threshold<1:p.error("threshold must be positive")
    if a.files:paths=a.files
    else:
        paths=[]
        for name in ("prehistory.csv","manifest.csv"):
            with (ROOT/"data"/name).open(encoding="utf-8") as f:
                paths.extend(a.cache/r["file_url"].split("/")[-1] for r in csv.DictReader(f))
    report,flags=run(paths,a.threshold,a.output)
    if not a.output:
        print(json.dumps(report,indent=2))
        for r in flags:print(json.dumps(r))
    else:print(f"Flagged {len(flags)} pair-days, {len(report['empty_files'])} empty files. See {a.output}")

