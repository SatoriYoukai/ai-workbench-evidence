"""Network-wide audit of boarding proxies in public MBTA LAMP daily exports.

Group by directed, platform-level stop pairs across a trip. The primary sample
is consecutive observed records separated by exactly one standard sequence
increment (+10) and 1..600 seconds between stop stamps. This is a diagnostic
of the archive, NOT a count of actual train departures or missing service.
"""
from __future__ import annotations
from pathlib import Path
import argparse,csv,gzip,json
from collections import Counter,defaultdict
from replay import ROOT,split,reader

PAIR_CTE="""
WITH r AS (
 SELECT route_id,direction_id,trip_id,vehicle_id,stop_id,parent_station,stop_sequence,
        stop_timestamp,move_timestamp,dwell_time_seconds,
        lag(stop_id) OVER w AS prev_id, lag(parent_station) OVER w AS prev_station,
        lag(stop_sequence) OVER w AS prev_seq, lag(stop_timestamp) OVER w AS prev_stop,
        lag(dwell_time_seconds) OVER w AS prev_dwell, lag(vehicle_id) OVER w AS prev_vehicle
 FROM read_parquet(?)
 WINDOW w AS (PARTITION BY route_id,direction_id,trip_id ORDER BY stop_sequence,stop_id)
), pairs AS (
 SELECT *, stop_timestamp-prev_stop AS dt,
        COALESCE(stop_timestamp-prev_stop BETWEEN 1 AND 600,false) AS eligible,
        (move_timestamp IS NULL) AS missing,
        COALESCE(move_timestamp BETWEEN prev_stop AND stop_timestamp,false) AS timed,
        COALESCE(prev_vehicle=vehicle_id,false) AS consistent
 FROM r WHERE prev_id IS NOT NULL AND stop_sequence-prev_seq=10
)
"""
QUERY=PAIR_CTE+"""
SELECT route_id,direction_id,prev_id,stop_id,prev_station,parent_station,
 count(*) AS n_seq10,
 count(*) FILTER (WHERE prev_stop IS NULL OR stop_timestamp IS NULL) AS no_pair_stamp,
 count(*) FILTER (WHERE dt<=0) AS nonpositive,
 count(*) FILTER (WHERE dt>600) AS over600,
 count(*) FILTER (WHERE eligible) AS eligible,
 count(*) FILTER (WHERE eligible AND missing) AS missing,
 count(*) FILTER (WHERE eligible AND NOT missing AND NOT timed) AS invalid,
 count(*) FILTER (WHERE eligible AND timed) AS timed,
 count(*) FILTER (WHERE eligible AND prev_dwell IS NULL) AS null_dwell,
 count(*) FILTER (WHERE eligible AND missing AND prev_dwell IS NULL) AS missing_both,
 count(*) FILTER (WHERE eligible AND timed AND prev_dwell=move_timestamp-prev_stop) AS dwell_identity,
 count(*) FILTER (WHERE eligible AND consistent) AS same_vehicle,
 count(*) FILTER (WHERE eligible AND consistent AND missing) AS same_vehicle_missing,
 count(*) FILTER (WHERE dt BETWEEN 1 AND 180) AS short,
 count(*) FILTER (WHERE dt BETWEEN 1 AND 180 AND missing) AS short_missing,
 count(*) FILTER (WHERE dt>0) AS all_positive,
 count(*) FILTER (WHERE dt>0 AND missing) AS all_positive_missing,
 sum(CASE WHEN eligible THEN dt ELSE 0 END) AS seconds_sum
 FROM pairs GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4
"""

def day_summary(c,path):
    r=c.execute(QUERY,[str(path)])
    fields=[col[0] for col in r.description]
    for values in r.fetchall():
        row=dict(zip(fields,values))
        assert row["eligible"]==row["missing"]+row["invalid"]+row["timed"]
        assert row["n_seq10"]==row["eligible"]+row["no_pair_stamp"]+row["nonpositive"]+row["over600"]
        yield row


def with_rates(summary):
    summary=dict(summary)
    for n,d in (("missing","eligible"),("timed","eligible"),("missing_both","eligible"),
                ("same_vehicle_missing","same_vehicle"),("short_missing","short"),
                ("all_positive_missing","all_positive"),("dwell_identity","timed"),
                ("seconds_sum","eligible")):
        summary[n+"_rate"]=round(summary[n]/summary[d],7) if summary[d] else None
    return summary


def write_table(path,rows):
    rows=list(rows)
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader();w.writerows(rows)


def run(cache,out,manifest,through):
    out.mkdir(exist_ok=True,parents=True)
    c=reader()
    agg=defaultdict(Counter);sizes={};raw_total=0
    with manifest.open(encoding="utf-8",newline="") as f:
        rows=[r for r in csv.DictReader(f) if r["service_date"]<=through]
    with gzip.open(out/"platform_day.csv.gz","wt",encoding="utf-8",newline="",compresslevel=2) as f:
        w=None
        for i,row in enumerate(rows):
            path=cache/row["file_url"].split("/")[-1]
            day=int(row["service_date"].replace("-",""))
            raw=c.execute("SELECT count(*) FROM read_parquet(?)",[str(path)]).fetchone()[0]
            raw_total+=raw;sizes[day]=raw
            for item in day_summary(c,path):
                keys=list(item)[:6]
                count_keys=list(item)[6:]
                key=tuple(item[k] for k in keys)
                for period in ("all", "dev" if day<=20261014 else "holdout"):
                    counter=agg[(period,key)]
                    counter.update({name:item[name] for name in count_keys})
                    counter.update({"days_seen":1,"eligible_days":int(item["eligible"]>0),
                                    "days_ge20":int(item["eligible"]>=20),
                                    "days_ge20_all_missing":int(item["eligible"]>=20 and item["missing"]==item["eligible"]),
                                    "days_ge20_near_missing":int(item["eligible"]>=20 and item["missing"]>=item["eligible"]*.95)})
                row_out={"date":day,**item}
                if w is None:
                    w=csv.DictWriter(f,fieldnames=list(row_out),lineterminator="\n")
                    w.writeheader()
                w.writerow(row_out)
            if i%20==0:print(f"Audited {i+1}/{len(rows)} calendar dates",flush=True)
    c.close()
    summary=[dict(period=period,**dict(zip(keys,key)),**with_rates(cnt)) for (period,key),cnt in agg.items()]
    summary.sort(key=lambda r:(r["period"],-r["missing"],r["route_id"],r["prev_id"]))
    write_table(out/"platform_pairs.csv",summary)
    write_table(out/"raw_coverage.csv",({"date":d,"source_rows":n} for d,n in sizes.items()))
    total=Counter()
    for (p,key),s in agg.items():
        if p=="all":total.update(s)
    report={"calendar_days":len(rows),"raw_rows":raw_total,
            "zero_row_days":[d for d,n in sizes.items() if n==0],
            "platform_pairs":len([r for r in summary if r["period"]=="all"]),
            "counts":{k:total[k] for k in count_keys}}
    # A predeclared eligibility screen avoids spotlighting one-off truncations.
    for p in ("all","dev","holdout"):
        usable=[r for r in summary if r["period"]==p and r["days_ge20"]>=30]
        flagged=[r for r in usable if r["missing_rate"]>=.95]
        report[p]={"screened_pairs":len(usable),"flagged_pairs":len(flagged),
                   "screened_n":sum(r["eligible"] for r in usable),
                   "screened_missing":sum(r["missing"] for r in usable),
                   "flagged_n":sum(r["eligible"] for r in flagged),
                   "flagged_missing":sum(r["missing"] for r in flagged)}
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--manifest",type=Path,default=ROOT/"data"/"manifest.csv")
    p.add_argument("--through",default="2026-12-30")
    a=p.parse_args()
    run(a.cache,a.output,a.manifest,a.through)

