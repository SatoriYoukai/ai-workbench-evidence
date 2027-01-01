"""Independent per-item tie-rank derivation. Reads only the two exported integer-count tables."""
from collections import Counter
from pathlib import Path
from fractions import Fraction
from itertools import accumulate
import csv,math,json,sys,hashlib
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from impact import curves,table
def levels(items):
    # A common priority ordering can simultaneously minimize or maximize
    # the count below each item on both axes, except within exact duplicates.
    vals=sorted(set(t for v,t in items));at={x:i for i,x in enumerate(vals)}
    bins=[0]*len(vals);groups=Counter(items)
    vs={}
    for v,t in sorted(groups):vs.setdefault(v,[]).append(t)
    out=[]
    for v,ts in vs.items():
        low=[0]+list(accumulate(bins))
        for t in ts:bins[at[t]]+=groups[v,t]
        hi=[0]+list(accumulate(bins))
        for t in ts:
            strict=low[at[t]]
            weak=hi[at[t]+1]
            mult=groups[v,t]
            assert weak>=strict+mult
            out.append((strict,weak,mult))
    return Counter(out)
def rates(level,n,k,rep):
    # Per-item win counts from C(b,k-1) or (b+1)^k-b^k. In random tie order,
    # each item has a uniform rank among the boundary items (same v or t).
    if rep:
        prefix=[i**k for i in range(n+1)]
    else:
        prefix=[0]*k+[1]
        for s in range(k+1,n+1):
            prefix.append(prefix[-1]*s//(s-k))
    best=worst=0
    avg=Counter()
    for (d,e,m),count in level.items():
        best+=count*(prefix[e]-prefix[e-m])
        worst+=count*(prefix[d+m]-prefix[d])
        avg[e-d]+=count*m*(prefix[e]-prefix[d])
    prob=lambda val:float(100*(1-Fraction(val,prefix[n])))
    a,b,c=map(prob,[best,sum(Fraction(v,d) for d,v in avg.items()),worst])
    assert a<=b<=c
    return a,b,c
if __name__=='__main__':
    loc=ROOT/'evidence';folder=ROOT.parent/'reference'
    files=curves(loc);expected=table(folder/'tie_bounds.csv')
    out=[];delta=[]
    for ds,table_ in files.items():
        z=levels([(a,b) for a,b,*_ in table_.values()])
        for row in expected:
            if row['dataset']!=ds:continue
            k=int(row['k']);rep=row['replace']=='True'
            nums=rates(z,len(table_),k,rep)
            err=max(abs(x-float(row[h])) for x,h in zip(nums,['min_change_pct','uniform_tie_change_pct','max_change_pct']))
            assert err<1e-11
            delta.append(err)
            if not rep and k==100:out.append((ds,*nums))
    assert len(delta)==57
    result=json.dumps(dict(n=len(delta),maximum_error=max(delta),k100=out),indent=2)
    print(result)
    (loc/'ties_check.json').write_text(result,encoding='utf8')

