"""Localize a direction-specific movement gap and audit neighboring controls."""
from __future__ import annotations
from collections import Counter,defaultdict
from pathlib import Path
from datetime import datetime
import csv,gzip,json,argparse
from replay import ROOT, TZ, reader
from results import write

TARGET=("70075","70077")
REVERSE=("70078","70076")
NEIGHBORS=(("70073","70075"),("70077","70079"),("70080","70078"),("70076","70074"))
PAIRS=(TARGET,REVERSE,*NEIGHBORS)


def local(value):
    return datetime.fromtimestamp(value,TZ).isoformat() if value else ""


def run(cache,out,manifests):
    paths=[]; rows_all=[]
    for manifest in manifests:
        with manifest.open(encoding="utf-8",newline="") as f:
            rows_all.extend(csv.DictReader(f))
    if len({r["service_date"] for r in rows_all})!=len(rows_all):raise ValueError("Overlapping manifests")
    rows_all.sort(key=lambda z:z["service_date"])
    out.mkdir(parents=True,exist_ok=True)
    c=reader();daily=[];groups=defaultdict(Counter);examples=[];timeline=[]
    for i,record in enumerate(rows_all):
        date=int(record["service_date"].replace("-",""))
        path=cache/record["file_url"].split("/")[-1]
        counts=defaultdict(Counter)
        # This direct same-trip join bypasses the network scan's window function.
        data=c.execute("""WITH z AS (
            SELECT direction_id,trip_id,stop_id,stop_sequence,stop_timestamp,move_timestamp,
                   dwell_time_seconds,vehicle_id,branch_route_id
            FROM read_parquet(?) WHERE route_id='Red' AND stop_id IN
                ('70073','70074','70075','70076','70077','70078','70079','70080'))
            SELECT p.direction_id,p.trip_id,p.stop_id,q.stop_id,p.stop_sequence,q.stop_sequence,
                   p.stop_timestamp,q.stop_timestamp,p.move_timestamp,q.move_timestamp,p.dwell_time_seconds,
                   p.vehicle_id=q.vehicle_id,p.branch_route_id
            FROM z p JOIN z q ON p.trip_id=q.trip_id AND p.direction_id=q.direction_id
            WHERE (p.direction_id=false AND (p.stop_id,q.stop_id) IN
                   (('70073','70075'),('70075','70077'),('70077','70079')))
               OR (p.direction_id=true AND (p.stop_id,q.stop_id) IN
                   (('70080','70078'),('70078','70076'),('70076','70074')))
            ORDER BY p.stop_timestamp, p.trip_id""",[str(path)]).fetchall()
        for dr,tid,u,v,a,b,s,t,firstmove,move,dwell,same,branch in data:
            pair=(u,v); num=counts[pair];num["same_trip_rows"]+=1
            if move is None:num["same_trip_missing"]+=1
            if a is None or b is None or b-a!=10:continue
            num["seq10"]+=1
            if s is None or t is None:continue
            if 0<t-s:
                num["positive"]+=1
                num["positive_missing"]+=int(move is None)
            if not 1<=t-s<=600:continue
            num["eligible"]+=1;num["missing"]+=int(move is None)
            num["missing_both"]+=int(move is None and dwell is None)
            num["same_vehicle"]+=int(same is True)
            num["first_move_known"]+=int(firstmove is not None)
            num["valid_move"]+=int(move is not None and s<=move<=t)
            if t-s<=180:
                num["short"]+=1;num["short_missing"]+=int(move is None)
            if pair==TARGET:
                if date==20260813:
                    examples.append({"service_date":date,"trip_id":tid,"branch":branch,
                                    "park_sequence":a,"dt_sequence":b,"park_arrival_epoch":s,
                                    "dt_move_epoch":move,"dt_arrival_epoch":t,"park_dwell_s":dwell,
                                    "park_arrival":local(s),"dt_move":local(move),"dt_arrival":local(t),
                                    "same_vehicle":bool(same)})
                timeline.append((date,tid,s,t,move))
        if date<20260701: period="extended_prior"
        elif date<20260813: period="prior"
        elif date==20260813: period="transition"
        elif date<20261015: period="after_dev"
        else: period="after_holdout"
        fields=("same_trip_rows","same_trip_missing","seq10","positive","positive_missing",
                "eligible","missing","missing_both","same_vehicle","first_move_known","valid_move",
                "short","short_missing")
        for u,v in PAIRS:
            row={k:counts[u,v][k] for k in fields}
            daily.append({"service_date":date,"period":period,"start":u,"end":v,**row})
            for p in ([period,"after"] if date>=20260814 else [period]):
                g=groups[p,u,v]
                g.update(row)
                g["calendar_days"]+=1
                g["usable_days"]+=int(row["eligible"]>0)
                g["missing_all_days"]+=int(row["eligible"]>0 and row["eligible"]==row["missing"])
        if i%60==0:print(f"Checked {i+1}/{len(rows_all)} days",flush=True)
    c.close()
    write(out/"red_daily.csv",daily)
    write(out/"red_groups.csv",({"period":p,"start":u,"end":v,**cnt}
                                  for (p,u,v),cnt in groups.items()))
    write(out/"transition_trips.csv",examples)
    # Find the longest consecutive missing sequence in arrival order, across
    # observations only. A zero-row date is explicitly not evidence of a gap.
    times=sorted(timeline,key=lambda r:(r[2],r[1]))
    best_begin=best_end=cursor=0
    for j,record in enumerate(times):
        if record[-1] is not None:cursor=j+1
        elif j+1-cursor>best_end-best_begin:best_begin,best_end=cursor,j+1
    def short_log(idx):
        if not 0<=idx<len(times):return None
        d,tid,p,q,m=times[idx]
        return {"date":d,"trip_id":tid,"park_stop":local(p),"dt_move":local(m),"dt_stop":local(q)}
    report={"calendar_days":len(rows_all),"selected_records":len(times),
            "missing_sequence":best_end-best_begin,"previous":short_log(best_begin-1),
            "first":short_log(best_begin),"last":short_log(best_end-1),"next":short_log(best_end)}
    (out/"breakpoint.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--manifest",type=Path,nargs="+",default=[ROOT/"data"/"manifest.csv"])
    args=p.parse_args()
    run(args.cache,args.output,args.manifest)

