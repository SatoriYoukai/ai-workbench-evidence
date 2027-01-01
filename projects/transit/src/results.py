"""Summaries for the incomplete-movement audit. Daily clusters preserve shared trains."""
from __future__ import annotations
import argparse
import csv
import gzip
import json
import statistics
import random
from pathlib import Path
from collections import defaultdict,Counter
from replay import ROOT,HORIZON


def write(path,rows):
    data=list(rows)
    with path.open("w",encoding="utf-8",newline="") as f:
        fields=list(dict.fromkeys(key for r in data for key in r))
        w=csv.DictWriter(f,fieldnames=fields,lineterminator="\n")
        w.writeheader();w.writerows(data)


def phase(date):
    if date<20260813:return "prior"
    if date==20260813:return "transition"
    if date<20261015:return "after_dev"
    return "after_holdout"


def fresh():
    return defaultdict(Counter)


def update(data,day,p,q,d,e):
    row=data[day]
    row["n"]+=1
    row["park_possible"]+=int(p<HORIZON)
    row["park_guaranteed"]+=int(q<HORIZON)
    row["park_identified"]+=int(p==q and q<HORIZON)
    row["walk_guaranteed"]+=int(e<HORIZON)
    row["both_guaranteed"]+=int(q<HORIZON and e<HORIZON)
    row["gain_low"]+=d-q
    row["gain_high"]+=e-p
    row["park_width"]+=q-p
    row["park_lo_sum"]+=p
    row["park_hi_sum"]+=q
    row["walk_lo_sum"]+=d
    row["walk_hi_sum"]+=e
    if q<d:row["park_strict"]+=1
    elif p>e:row["walk_strict"]+=1
    elif p==q==d==e<HORIZON:row["tie_identified"]+=1
    elif p==q==d==e==HORIZON:row["both_censored"]+=1
    else:
        row["unresolved"]+=1
        if q==d:row["park_or_tie"]+=1
        elif e==p:row["walk_or_tie"]+=1
        else:row["order_can_reverse"]+=1


def collapse(period,method,table):
    out=Counter()
    for row in table.values():out.update(row)
    n=out["n"]
    labels=("n","park_possible","park_guaranteed","park_identified","walk_guaranteed","both_guaranteed",
            "park_strict","walk_strict","tie_identified","unresolved","both_censored")
    total=sum(out[k] for k in labels[-5:])
    assert total==n and out["gain_low"]<=out["gain_high"]
    result={"period":period,"scenario":method,"days":len(table),**{k:out[k] for k in labels}}
    for k in ("park_or_tie","walk_or_tie","order_can_reverse"):result[k]=out[k]
    assert out["unresolved"]==sum(out[k] for k in ("park_or_tie","walk_or_tie","order_can_reverse"))
    for k in ("gain_low","gain_high","park_width","park_lo_sum","park_hi_sum","walk_lo_sum","walk_hi_sum"):
        result[k.removesuffix("_sum")+"_mean_s"]=round(out[k]/n,5)
    result["days_positive_lower"]=sum(v["gain_low"]>0 for v in table.values())
    result["days_negative_upper"]=sum(v["gain_high"]<0 for v in table.values())
    result["equal_day_lower_s"]=round(statistics.mean(v["gain_low"]/v["n"] for v in table.values()),5)
    result["equal_day_upper_s"]=round(statistics.mean(v["gain_high"]/v["n"] for v in table.values()),5)
    return result


def mask_add(record,side,run):
    lo=record[f"{side}_recorded_lo"]; hi=record[f"{side}_recorded_hi"]
    if hi>=HORIZON or hi!=lo:return
    low=record[f"{side}_mask_valid_lo"]; high=record[f"{side}_mask_valid_hi"]
    run["n"]+=1
    run["covered"]+=int(low<=lo<=high)
    run["exact"]+=int(low==high)
    run["width"]+=high-low
    run["width_ge300"]+=int(high-low>=300)
    # Point rules are scored once in imputation.py, which breaks equal
    # departure times by trip ID. The lower envelope would use hindsight.


def resample(data,draws=5000):
    # Resample whole service dates. This measures between-day heterogeneity,
    # not uncertainty about unobserved trains or the data collection process.
    rng=random.Random(20270101)
    rows=list(data.values())
    lows=[];highs=[]
    for _ in range(draws):
        sample=rng.choices(rows,k=len(rows))
        n=sum(row["n"] for row in sample)
        lows.append(sum(row["gain_low"] for row in sample)/n)
        highs.append(sum(row["gain_high"] for row in sample)/n)
    lows.sort();highs.sort()
    return {"days":len(rows),"draws":draws,"seed":20270101,
            "lower_endpoint_range_s":[round(lows[j],4) for j in (draws//40,39*draws//40-1)],
            "upper_endpoint_range_s":[round(highs[j],4) for j in (draws//40,39*draws//40-1)]}


def run(out):
    tables=defaultdict(fresh)
    masking=defaultdict(Counter)
    with gzip.open(out/"transfer_bounds.csv.gz","rt",encoding="utf-8") as f:
        for event in csv.DictReader(f):
            rec={k:int(v) for k,v in event.items() if k not in ("feeder_line","feeder_trip") and not k.endswith("_trains")}
            day=rec["service_date"]
            period=phase(day)
            if period in ("prior","transition"):mask_add(rec,"park",masking[period,"park"])
            mask_add(rec,"north",masking[period,"north"])
            def consume(method,p0="interval",d0="interval",unknown=False):
                p,q=rec[f"park_{p0}_lo"],rec[f"park_{p0}_hi"]
                d,e=rec[f"dt_{d0}_lo"],rec[f"dt_{d0}_hi"]
                if unknown and rec["incomplete_nearby"]:p,q,d,e=0,HORIZON,0,HORIZON
                update(tables[period,method],day,p,q,d,e)
            for method in ("interval","recorded","strict","hidden","shortest","slow","door","platform"):
                consume(method,method,method)
            consume("park_slow30_dt_fast30","slow30","fast30")
            consume("park_fast30_dt_slow30","fast30","slow30")
            if not rec["incomplete_nearby"]:consume("complete_neighborhood")
            if rec["strong_feeder"]:consume("observed_approach")
            if not rec["prefix_flag"]:consume("exclude_nonrev","without_prefix","without_prefix")
            if event["feeder_trip"].isdecimal():consume("numeric_ids","numeric","numeric")
            if rec["simultaneous_vehicle_rows"]==1:consume("unambiguous_vehicle")
            if rec["strong_feeder"] and not rec["prefix_flag"] and rec["simultaneous_vehicle_rows"]==1 and rec["same_trip_rows"]==1:
                consume("clean_ids","without_prefix","without_prefix")
            if not rec["incomplete_nearby"] and rec["strong_feeder"]:
                consume("both_quality_checks","strict","strict")
            consume("unrestricted_near_incomplete",unknown=True)
            if rec["park_interval_hi"]<HORIZON and rec["dt_interval_hi"]<HORIZON:consume("both_in_horizon")
            consume(event["feeder_line"])
            consume("weekday" if dt_weekday(day)<5 else "weekend")
            consume("hour_"+str(rec["clock"]//3600))

    summaries=[collapse(p,method,table) for (p,method),table in tables.items()]
    write(out/"comparisons.csv",summaries)
    daily=[{"date":day,**collapse(period,method,{day:row})}
           for (period,method),table in tables.items() if method=="interval"
           for day,row in table.items()]
    write(out/"daily.csv",daily)
    masked=[]
    for (p,s),v in masking.items():
        n=v["n"]
        masked.append({"period":p,"corridor":s,**v,
                       "mean_width_s":round(v["width"]/n,4)})
        if v["covered"]!=n:raise ValueError(("Masking coverage failed",p,s,v))
    write(out/"masked_controls.csv",masked)
    clusters={p:resample(d) for (p,m),d in tables.items() if m=="interval"}
    (out/"resample.json").write_text(json.dumps(clusters,indent=2)+"\n",encoding="utf-8")
    print(json.dumps([s for s in summaries if s["period"]=="after_holdout" and
                      s["scenario"] in ("interval","recorded","shortest","both_quality_checks","unrestricted_near_incomplete")],indent=2))


from functools import lru_cache
import datetime

@lru_cache(None)
def dt_weekday(day):
    return datetime.datetime.strptime(str(day),"%Y%m%d").weekday()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    run(args.output)

