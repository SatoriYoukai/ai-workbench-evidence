"""Sharp clipped totals for one shared train timetable per service date.

Departures use independent closed integer intervals with fixed downstream
arrival proxies. The timetable fixes a priority ordering for simultaneous
departures. No claim about true times or physical service follows.
"""
from __future__ import annotations
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from pathlib import Path
from typing import NamedTuple
import argparse,csv,gzip,json
from intervals import Interval,Index,PLANNING,query_day,route_entries,indexes
from replay import HORIZON,ROOT,reader
from results import phase,write


class Plan(NamedTuple):
    score: int
    departures: tuple[int,...]
    priority: tuple[int,...]
    peak_states: int
    max_optional: int


def evaluate(rows,events,delta,departures,priority,horizon=HORIZON):
    """Direct replay with the same trip order at all readiness thresholds."""
    assert len(rows)==len(departures)==len(priority)
    assert all(z.lo<=d<=z.hi<=z.dest for z,d in zip(rows,departures))
    ordered=sorted((d,priority[i],i,z.dest) for i,(d,z) in enumerate(zip(departures,rows)))
    ds=[x[0] for x in ordered]
    values=[]
    for t in events:
        i=bisect_left(ds,t+delta)
        values.append(horizon if i==len(ds) else min(horizon,ordered[i][3]-t))
    return sum(values)


def choose(rows,events,delta,maximum=False,horizon=HORIZON):
    """Optimize one path, returning a replayable timetable.

    Work backwards over distinct ready instants. A train whose latest possible
    bin has been reached is assigned now, or remains pending if an earlier bin
    is possible. A state only needs the pending train IDs and the next chosen
    destination. Different timetables with the same state have the same possible
    futures, so only their best accumulated score is retained. In each bin a
    feasible winner with extreme destination dominates all other winners for
    that same assignment, because clipping is monotone in destination time.
    """
    if delta<0 or horizon<0 or any(x.lo>x.hi or x.hi>x.dest for x in rows):
        raise ValueError("Invalid intervals or thresholds")
    mult=Counter(t+delta for t in events)
    ready=sorted(mult)
    lower=[];upper_bins=defaultdict(list)
    for i,z in enumerate(rows):
        lower.append(bisect_right(ready,z.lo))
        upper_bins[bisect_right(ready,z.hi)].append(i)
    sign=1 if maximum else -1
    dp={((),None):(0,None)}
    peak=1;max_optional=0
    for k in range(len(ready),0,-1):
        boundary=ready[k-1]
        t=boundary-delta
        count=mult[boundary]
        def endpoint(i):
            return min(ready[k]-1,rows[i].hi) if k<len(ready) else rows[i].hi
        nxt={}
        starts=tuple(upper_bins[k])
        for (pending,later),(score,trail) in dp.items():
            active=pending+starts
            forced=tuple(i for i in active if lower[i]==k)
            optional=tuple(i for i in active if lower[i]<k)
            assert len(forced)+len(optional)==len(active)
            max_optional=max(max_optional,len(optional))
            for mask in range(1<<len(optional)):
                assigned=forced+tuple(i for j,i in enumerate(optional) if mask>>j&1)
                remain=tuple(i for j,i in enumerate(optional) if not mask>>j&1)
                if assigned:
                    deadline=min(endpoint(i) for i in assigned)
                    win=max((i for i in assigned if rows[i].lo<=deadline),
                            key=lambda i:sign*rows[i].dest)
                    first=rows[win].dest
                else:
                    win=None
                    first=later
                increment=count*(horizon if first is None else min(horizon,first-t))
                value=score+increment
                key=(remain,first)
                if key not in nxt or sign*value>sign*nxt[key][0]:
                    if assigned:
                        block=tuple((i,max(boundary,rows[i].lo) if i==win else endpoint(i),
                                     int(i!=win)) for i in assigned)
                        link=(trail,block)
                    else:link=trail
                    nxt[key]=(value,link)
        dp=nxt
        peak=max(peak,len(dp))
    (pending,_),(total,trail)=max(dp.items(),key=lambda kv:sign*kv[1][0])
    times=[None]*len(rows);priority=[1]*len(rows)
    for i in pending+tuple(upper_bins[0]):times[i]=rows[i].lo
    while trail:
        trail,block=trail
        for i,d,p in block:
            assert times[i] is None
            times[i]=d;priority[i]=p
    assert total==evaluate(rows,events,delta,times,priority,horizon)
    return Plan(total,tuple(times),tuple(priority),peak,max_optional)


def scores(rows,events,delta):
    idx=Index(rows)
    individual=[idx.board(t,t+delta) for t in events]
    joint=[choose(rows,events,delta,maximum) for maximum in (False,True)]
    data={"outer_lo":sum(z.lower for z in individual),"outer_hi":sum(z.upper for z in individual),
          "joint_lo":joint[0].score,"joint_hi":joint[1].score,
          "peak_states":max(z.peak_states for z in joint),
          "max_optional":max(z.max_optional for z in joint)}
    assert data["outer_lo"]<=data["joint_lo"]<=data["joint_hi"]<=data["outer_hi"]
    return data,joint


def run(cache,out,manifest):
    out.mkdir(exist_ok=True,parents=True)
    c=reader()
    with manifest.open(encoding="utf-8") as f:
        paths=[cache/r["file_url"].split("/")[-1] for r in csv.DictReader(f)]
    daily=[]
    with gzip.open(out/"timetables.csv.gz","wt",encoding="utf-8",newline="",compresslevel=3) as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["date","route","i","trip_id","lo","hi","dest","min_departure","min_priority",
                   "max_departure","max_priority"])
        for path in paths:
            date=int(path.name[:10].replace("-",""))
            anchor,green,red,*_=query_day(c,path)
            events=[r[0] for r in green]
            if not events:continue
            for route in ("park","dt"):
                book=indexes(route_entries(red,route)[0])
                for mode in ("interval","platform","hidden"):
                    rows=book[mode].x
                    stats,(small,large)=scores(rows,events,PLANNING[route])
                    daily.append(dict(date=date,period=phase(date),route=route,mode=mode,
                                      n=len(events),trains=len(rows),**stats))
                    if mode!="interval":continue
                    for i,z in enumerate(rows):
                        w.writerow([date,route,i,z.trip,z.lo,z.hi,z.dest,small.departures[i],
                                    small.priority[i],large.departures[i],large.priority[i]])
    c.close()
    write(out/"daily.csv",daily)
    totals=defaultdict(lambda: defaultdict(Counter))
    for r in daily:
        v=totals[(r["period"],r["mode"])][r["route"]]
        for key in ("outer_lo","outer_hi","joint_lo","joint_hi","n"):v[key]+=r[key]
        for key in ("peak_states","max_optional"):v[key]=max(v[key],r[key])
        v["days"]+=1
        v["days_tightened"]+=int(r["outer_lo"]!=r["joint_lo"] or r["outer_hi"]!=r["joint_hi"])
    summary=[]
    for (period,mode),routes in totals.items():
        p,d=routes["park"],routes["dt"]
        assert p["n"]==d["n"]
        n=p["n"]
        row=dict(period=period,mode=mode,n=n,days=p["days"],
                 peak_states=max(d["peak_states"],p["peak_states"]),
                 max_optional=max(d["max_optional"],p["max_optional"]),
                 park_days_tightened=p["days_tightened"],dt_days_tightened=d["days_tightened"])
        for kind in ("outer","joint"):
            for side,other in (("lo","hi"),("hi","lo")):
                delta=d[kind+"_"+side]-p[kind+"_"+other]
                row[kind+"_"+side+"_total_s"]=delta
                row[kind+"_"+side+"_mean_s"]=round(delta/n,7)
        summary.append(row)
    write(out/"summary.csv",summary)
    print(json.dumps([r for r in summary if r["period"]=="after_holdout"],indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--manifest",type=Path,default=ROOT/"data"/"manifest.csv")
    args=p.parse_args()
    run(args.cache,args.output,args.manifest)

