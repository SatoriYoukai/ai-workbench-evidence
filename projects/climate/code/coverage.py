"""Post-study certificate diagnostic; primary raw test is separate.

A direct hourly reference is available for every 24-observation date. For the
six-minute profile, compare to complete unflagged LST maxima only to flag
potential inconsistencies; that is a consistency check, not point validation.
UTC snapshots are unpadded so one endpoint date per station is unavailable.
"""
from pathlib import Path
import os,csv,gzip,datetime as dt,collections
from pointcheck import plan,RAW,load,brief
from certify import bound,day_from_payload
from peaks import peak_rule
from historical_qa import write
WORK=Path(os.getenv('TIDE_WORK',str(RAW.parent/'processed')))

def reference(sid,kind):
    if kind=='h':
        with gzip.open(WORK/'by_station'/f'{sid}_h_lst.csv.gz','rt',encoding='utf8') as g:
            return {dt.date.fromisoformat(z['date']):int(float(z['raw_high'])) for z in csv.DictReader(g) if int(z['n'])==24}
    return {d:r['Max'][0] for d,r in brief(RAW/'daily'/f'{sid}_6.json.gz').items()
            if 'Max' in r and r['Max'][2:]==(100,0)}

def main():
    data=[]
    span=tuple(dt.date(2016,1,1)+dt.timedelta(days=j) for j in range((dt.date(2026,1,1)-dt.date(2016,1,1)).days))
    for s in plan():
        sid=s['id'];off=int(s['timezonecorr']);th=round(1000*s['floodlevels']['nos_minor'])
        for kind,step in [('h',60),('6',6)]:
            src=RAW/'utc'/f'{sid}_{kind}.json.gz'
            ext=day_from_payload(load(src),kind)
            allmax={d:r.get('Max') for d,r in brief(src,kind).items()}
            ref=reference(sid,kind)
            counts=collections.Counter()
            for d in span:
                b=bound(d,off,step,ext)
                p=b.reaches(th) if b is not None else None
                a=peak_rule(d,off,step,allmax,th)
                if a is not None and b and a!=p:raise ValueError((sid,d,kind,'contradictory rules'))
                counts['days']+=1;counts['reference_available']+=d in ref
                counts['bounds']+=b is not None;counts['point_identified']+=bool(b and b.high_lo==b.high_hi)
                counts['bounds_decide']+=p is not None
                counts['max_only_identical_gate']+=a is not None and b is not None
                counts['max_only']+=a is not None
                counts['added_by_minimum']+=p is not None and a is None
                counts['lost_due_to_pair_gate']+=a is not None and b is None
                counts['any_decision']+=p is not None or a is not None
                counts['bounds_reference_checked']+=b is not None and d in ref
                counts['bounds_miss']+=bool(b and d in ref and not b.high_lo<=ref[d]<=b.high_hi)
                for name,f in [('bounds',p),('max',a)]:
                    counts[name+'_checked']+=f is not None and d in ref
                    counts[name+'_wrong']+=f is not None and d in ref and bool(ref[d]>=th)!=f
                    counts[name+'_unverified']+=f is not None and d not in ref
            data.append(dict(station=sid,step=step,reference='LST_raw_24' if step==60 else 'LST_peak_summary_only',offset=off,threshold=th,**counts))
    write('certificate_coverage.csv',data)
    for k in (6,60):
        print(k,{c:sum(z[c] for z in data if z['step']==k) for c in counts})
if __name__=='__main__':main()
