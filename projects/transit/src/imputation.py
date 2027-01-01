"""Retrospective comparison against empirical conditional dwell-time imputation.

This task deliberately hides a valid recorded departure within a timestamp
triple. Intervals containing all admissible stamps are expected to cover it
by construction. The empirical comparison is the number of informative
singleton results and the errors made by point or narrower timing rules.
"""
from __future__ import annotations
from collections import defaultdict,Counter
from pathlib import Path
import argparse,datetime as dt,csv,json,math
from replay import ROOT, reader, HORIZON
from intervals import Interval,Index,query_day,route_entries
from results import write


def dates(cache,manifest):
    with manifest.open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            d=dt.date.fromisoformat(row["service_date"])
            yield int(d.strftime("%Y%m%d")), int(d.weekday()>=5),cache/row["file_url"].split("/")[-1]


def cells(side,z,anchor,weekend):
    band=(z.start-anchor)//7200
    run=(z.next-z.start)//15
    return ((side,run,band,weekend),(side,run,band),(side,run),(side,))


def fit(c,cache,manifest):
    data=defaultdict(list)
    for date,weekend,path in dates(cache,manifest):
        if date>20260630: raise ValueError("Calibration period unexpectedly includes later dates")
        anchor,_,red,*_=query_day(c,path)
        for side in ("park","north"):
            records,_=route_entries(red,side)
            for z in records:
                if z.move is None:continue
                for cell in cells(side,z,anchor,weekend):data[cell].append(z.move-z.start)
    rules={}
    for key,values in sorted(data.items()):
        if len(values)<30:continue
        values.sort()
        q=[values[round((len(values)-1)*f)] for f in (.05,.5,.95)]
        rules[key]=(len(values),*q)
    return rules


def compare_books(trains,side,anchor,weekend,rules):
    candidates=defaultdict(list)
    for z in trains:
        if z.move is None:continue
        key=next(cell for cell in cells(side,z,anchor,weekend) if cell in rules)
        _,lo,median,hi=rules[key]
        first=z.start;second=z.next
        def add(name,lb,ub):
            candidates[name].append(Interval(z.trip,min(lb,second),min(ub,second),z.dest))
        add("recorded",z.move,z.move)
        add("endpoints",first,second)
        add("empirical90",first+lo,first+hi)
        for name,x in (("stop",first),("midpoint",(first+second)//2),
                       ("historical",first+rules[(side,)][2]),
                       ("conditional",first+median)):
            add(name,x,x)
    names=("recorded","endpoints","empirical90","stop","midpoint","historical","conditional")
    return {name:Index(candidates[name]) for name in names}


def run(cache,out,main_manifest,prior_manifest):
    c=reader()
    rules=fit(c,cache,prior_manifest)
    write(out/"imputation_cells.csv",({"key":"|".join(str(v) for v in k),"n":n,
             "q05":a,"median":b,"q95":d} for k,(n,a,b,d) in rules.items()))
    results=defaultdict(Counter)
    for date,weekend,path in dates(cache,main_manifest):
        if date<20260813:side="park"
        elif date>=20261015:side="north"
        else:continue
        anchor,green,red,*_=query_day(c,path)
        records,_=route_entries(red,side)
        indexes=compare_books(records,side,anchor,weekend,rules)
        for t,line,tid,seq,vehicle in green:
            r=indexes["recorded"].board(t,t+133)
            if r.lower!=r.upper or r.upper>=HORIZON:continue
            true=r.lower
            reference=indexes["endpoints"].board(t,t+133)
            assert reference.lower<=true<=reference.upper
            ambiguous=reference.lower!=reference.upper
            for method,index in indexes.items():
                if method=="recorded":continue
                est=index.board(t,t+133)
                low,high=est.lower,est.upper
                # A deterministic, lexicographic tie-break uses the train key,
                # not the eventual destination arrival, for point predictions.
                if method not in ("endpoints","empirical90") and low!=high:
                    z=min(est.candidates,key=lambda r:r.trip)
                    low=high=min(HORIZON,z.dest-t)
                agg=results[(side,method)]
                agg["n"]+=1
                agg["covered"]+=int(low<=true<=high)
                agg["width_sum"]+=high-low
                agg["singletons"]+=int(low==high)
                agg["wrong_singletons"]+=int(low==high!=true)
                if method not in ("endpoints","empirical90"):
                    err=abs(low-true)
                    agg["mae_sum"]+=err
                    agg["error_300"]+=int(err>=300)
                    agg["ambiguous"]+=int(ambiguous)
                    agg["wrong_ambiguous"]+=int(ambiguous and err>0)
                    agg["wrong_certain"]+=int(not ambiguous and err>0)
    rows=[]
    for (side,method),cnt in results.items():
        n=cnt["n"]
        rows.append({"side":side,"method":method,**cnt,
                     "mae_s":round(cnt["mae_sum"]/n,4) if "mae_sum" in cnt else "",
                     "width_s":round(cnt["width_sum"]/n,4)})
        if method=="endpoints":assert cnt["covered"]==n and cnt["wrong_singletons"]==0
        if "wrong_certain" in cnt:assert cnt["wrong_certain"]==0
    write(out/"imputation.csv",rows)
    print(json.dumps(rows,indent=2))
    c.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--manifest",type=Path,default=ROOT/"data"/"manifest.csv")
    p.add_argument("--calibration",type=Path,default=ROOT/"data"/"prehistory.csv")
    args=p.parse_args()
    run(args.cache,args.output,args.manifest,args.calibration)

