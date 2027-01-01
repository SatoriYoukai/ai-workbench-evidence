"""Time-ordered train progress, using messages no newer than the decision cutoff.

A rider may miss a train that appears to be close. For each known train we
estimate the distribution of its departure from the transfer platform from an
early calibration period. We integrate catch risk and fallback headways instead
of pretending that the first point forecast is certain. Release-time limitations
are measured separately. Only calibration links use later stops.
"""
from __future__ import annotations
from collections import defaultdict, Counter
from pathlib import Path
import argparse
import bisect
import csv
import gzip
import json
import math
import statistics
from replay import (FEEDER, STATIONS, TIMES, LAGS, ORANGE, GREEN, O_PATH, G_PATH,
                    DEFAULT_LAG, ROOT, read_day, reader, boarding_books, index_day)

CALIBRATION_END = 20260714
DAYSTART = 21600
DAYEND = 79200
# Trunk passage times are all that is required at prediction. No trip
# headsign, terminus, or retrospective train duration enters the predictor.
SIGNALS = {v:k for k,v in STATIONS.items()}
RANK = {k:i for i,k in enumerate(STATIONS)}
ANCHOR = {(1,"o"):"ostate",(0,"o"):"odtx",(1,"g"):"ggov",(0,"g"):"gpark"}


def quantile(values,q):
    return values[max(0,min(len(values)-1,round((len(values)-1)*q)))]


def calibrate(paths):
    """Fit travel intervals on a fixed period strictly before policy training."""
    raw=defaultdict(list)
    c=reader()
    for date,path in paths:
        if date>CALIBRATION_END: break
        _,rows=read_day(c,path)
        trips=index_day(rows)
        for blue,(route,direction,origin,following) in FEEDER.items():
            for (rt,dr,trip_id),stops in trips.items():
                if rt!=route or dr!=direction:continue
                first=stops.get(origin); second=stops.get(following)
                if not(first and second and first.arrival and second.arrival and first.seq+10==second.seq):continue
                travel=second.arrival-first.arrival
                if 0<travel<=900:raw[f"{blue}f"].append(travel)
            for side,path0,routes in [("o",O_PATH[blue:],ORANGE),("g",G_PATH[blue:],GREEN)]:
                key=f"{blue}{side}"
                rides=boarding_books(trips,path0,routes,Counter())["main"].rides
                for i,r in enumerate(rides):
                    if i:
                        gap=r.departure-rides[i-1].departure
                        if 0<gap<1800:raw[key+"_head"].append(gap)
                    if r.arrival:
                        runtime=r.arrival-r.departure
                        if 0<runtime<1200:raw[key+"_run"].append(runtime)
                    t=trips[(r.route,True,r.trip)]
                    for sid,row in t.items():
                        station=SIGNALS.get(sid)
                        if not station or station[0]!=side or RANK[station]>RANK[ANCHOR[blue,side]]: continue
                        if not row.arrival:continue
                        travel=r.departure-row.arrival
                        if 0<=travel<1500:raw[key+"_"+station].append(travel)
    c.close()
    params={}
    for key,values in sorted(raw.items()):
        v=sorted(values)
        if len(v)<80:raise RuntimeError("Insufficient calibration observations: "+key)
        # A conservative floor covers second-level rounding and unobserved dwell.
        params[key]={"n":len(v),"median":quantile(v,.5),"q25":quantile(v,.25),"q75":quantile(v,.75),
                     "sd":round(max(12,(quantile(v,.75)-quantile(v,.25))/1.349),3)}
    return params


def stream(rows):
    """Project *only* arrival messages for the two pertinent trunk directions."""
    return sorted((row.arrival, row.route, row.trip, SIGNALS[row.stop])
                  for row in rows if row.arrival is not None and row.direction
                  and ((row.route in ORANGE and SIGNALS.get(row.stop,"").startswith("o"))
                       or (row.route in GREEN and SIGNALS.get(row.stop,"").startswith("g"))))


class Tracker:
    """Consume in timestamp order, with no ability to consult later calls."""
    def __init__(self):
        self.latest={"o":{},"g":{}}
        self.station={}
        self.last=0
    def update(self,msg):
        stamp,route,trip,name=msg
        if stamp<self.last: raise ValueError("Out-of-order event")
        self.last=stamp
        side=name[0]; tr=self.latest[side]
        old=tr.get((route,trip))
        previous=None
        if old and RANK[old[1]]==RANK[name]-1 and stamp>old[0]:
            previous=stamp-old[0]
        # Non-monotonic stop sequence in source: a new signal at an earlier
        # station is accepted; we do not repair it using that vehicle's future.
        tr[(route,trip)]=(stamp,name,previous)
        self.station[name]=stamp

    def features(self,params,t,blue,side,lag,walk=None):
        if self.last>t-lag: raise ValueError("Future observation reached the tracker")
        anchor=ANCHOR[blue,side]; key=f"{blue}{side}"
        pre=params[f"{blue}f"] if side=="g" else {"median":0,"sd":0}
        planned=TIMES["planning"][blue][side=="g"] if walk is None else walk
        ready=planned+pre["median"]
        typical_gap=params[key+"_head"]["median"]
        typical_run=params[key+"_run"]["median"]
        points=[]
        for stamp,name,previous in self.latest[side].values():
            if RANK[name]>RANK[anchor] or stamp<t-1200:continue
            p=params[key+"_"+name]
            age=t-stamp
            mu=p["median"]-age
            sd=math.hypot(p["sd"],pre["sd"])
            z=(mu-ready)/sd
            if z < -5: continue
            # Probability a departure occurs *after* the passenger becomes ready.
            catch=.5*math.erfc(-z/math.sqrt(2))
            points.append((mu,sd,catch,age,RANK[anchor]-RANK[name],previous or 0))
        points.sort()
        # First acceptable nominal departure is a strong simple point estimator.
        nominal=[a[0] for a in points if a[0]>=ready]
        staleness=min(3600,t-self.station.get(anchor,t-3600))
        cadence=min(2400,max(0,typical_gap-staleness))
        readiness_gap=max(0,ready-cadence)
        extrapolated=cadence+math.ceil(readiness_gap/typical_gap)*typical_gap
        fallback=max(ready+typical_gap*.5,extrapolated)
        fresh=min([min(3600,t-self.station.get(name,t-3600)) for name in STATIONS
                   if name[0]==side and RANK[name]<=RANK[anchor]])
        if fresh>=1200: fallback=1800-typical_run
        nominal_eta=(nominal[0] if nominal else fallback)+typical_run
        # Approximate independent catch probabilities across sorted candidates.
        # A learned residual can correct common feeder and headway dependence.
        survival=1.; expected=0.; first_future=0.; last=ready
        for mu,sd,p,*_ in points:
            z=(mu-ready)/sd
            conditional=mu+sd*math.exp(-.5*z*z)/(math.sqrt(2*math.pi)*max(p,1e-12))
            expected+=survival*p*conditional
            first_future+=survival*p*(conditional<=ready+90)
            survival*=1-p
            last=max(last,mu)
        expected+=survival*max(last+typical_gap*.5,fallback)
        out={"nominal":min(1800,nominal_eta),"soft":min(1800,expected+typical_run),
             "coverage":1-survival,"soon":first_future,"fresh":fresh,
             "n":len(points),"fallback":fallback,"closest":min((abs(q[0]-ready) for q in points),default=1800)}
        for i in range(3):
            mu,sd,p,age,d,prev=points[i] if i<len(points) else (1800,0,0,3600,99,0)
            out.update({f"slack{i}":mu-ready,f"risk{i}":1-p,f"age{i}":age,
                        f"hops{i}":d,f"prev{i}":prev})
        return {f"tr_{side}_{k}":round(v,4) for k,v in out.items()}


def replay_messages(messages,decisions,params,lag=DEFAULT_LAG):
    """Process decision list in event time and return records in its original order."""
    tracker=Tracker(); j=0; output=[None]*len(decisions)
    for i,(t,blue) in sorted(enumerate(decisions),key=lambda x:x[1]):
        while j<len(messages) and messages[j][0]<=t-lag:
            tracker.update(messages[j]);j+=1
        out={}
        for side in ("o","g"):
            out.update(tracker.features(params,t,blue,side,lag))
        for name in ("soft","nominal","fresh","coverage","closest"):
            out["tr_diff_"+name]=round(out["tr_o_"+name]-out["tr_g_"+name],4)
        output[i]=out
    return output


def sequential_events(root):
    """Read only keys from the outcome table, never any realized travel times."""
    import itertools
    with gzip.open(root/"events.csv.gz","rt",encoding="utf-8",newline="") as f:
        rows=csv.DictReader(f)
        for day,record in itertools.groupby(rows,key=lambda r:r["service_date"]):
            events=[(int(r["t"]),int(r["blue"]),r["trip_id"]) for r in record]
            yield int(day),events


def run(cache,out,manifest,lags):
    with manifest.open(encoding="utf-8",newline="") as f:
        paths=[(int(r["service_date"].replace("-","")),cache/r["file_url"].split("/")[-1])
               for r in csv.DictReader(f)]
    params=calibrate(paths)
    (out/"calibration.json").write_text(json.dumps(params,indent=2)+"\n",encoding="utf-8")
    from contextlib import ExitStack
    with ExitStack() as stack:
        handles={lag:stack.enter_context(gzip.open(out/f"history_{lag}.csv.gz","wt",encoding="utf-8",newline="",compresslevel=2))
                 for lag in lags}
        writers={}
        c=reader()
        paths=dict(paths)
        for i,(day,events) in enumerate(sequential_events(out)):
            _,rows=read_day(c,paths[day])
            msgs=stream(rows)
            dec=[(t,b) for t,b,_ in events]
            for lag in lags:
                feats=replay_messages(msgs,dec,params,lag)
                for (t,b,tid),feat in zip(events,feats):
                    row={"service_date":day,"t":t,"blue":b,"trip_id":tid,**feat}
                    if lag not in writers:
                        w=csv.DictWriter(handles[lag],fieldnames=list(row),lineterminator="\n")
                        w.writeheader()
                        writers[lag]=w
                    writers[lag].writerow(row)
            if i%20==0:print(f"Linked {i+1} days with observed decisions",flush=True)
        c.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--manifest",type=Path,default=ROOT/"data"/"manifest.csv")
    p.add_argument("--lags",type=int,nargs="+",default=list(LAGS))
    args=p.parse_args()
    run(args.cache,args.output,args.manifest,args.lags)
if __name__=="__main__":main()

