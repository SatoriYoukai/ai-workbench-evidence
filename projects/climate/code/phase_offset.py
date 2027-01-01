"""Diagnostic of a common split time across fixed calendar dates.

No percentages or reported peak/trough times enter the score. Inputs are selected
by scheduled date, quality and failure of at least one all-day numerical extremum.
We scan all 240 possible six-minute UTC phases from the point series. The raw
prefix or suffix must reproduce BOTH numerical extreme levels to count.
"""
from itertools import accumulate
from collections import Counter
from diagnostics import data
from pointcheck import get_data
from historical_qa import write
from datetime import date
import math
def main():
    fixed=data('earlier_point_checks.csv')+[r for r in data('boundary_6min.csv') if r['group']!='LST_Dec2024']
    if len(fixed)!=2261 or len({(r['station'],r['day']) for r in fixed})!=len(fixed):raise ValueError('fixed calendar panel')
    rows=[];miss={d:Counter() for d in range(-120,120)}
    cohorts={};eligible=0
    for r in fixed:
        if r['clean']!='1' or r['min_flag']!='0' or r['max_flag']!='0':continue
        eligible+=1
        a=int(r['max_reported']);b=int(r['min_reported'])
        if (a,b)==(int(r['max_actual']),int(r['min_actual'])):continue
        day=date.fromisoformat(r['day']);sid=r['station'];off=int(r['offset'])
        (x,flags),_,_=get_data(sid,day)
        assert not any(flags.values()) and None not in x and (max(x),min(x))!=(a,b)
        # Forward and reverse cumulative extrema avoid enumerating the data twice for each split.
        hi=list(accumulate(x,max));lo=list(accumulate(x,min))
        hi2=list(accumulate(reversed(x),max))[::-1];lo2=list(accumulate(reversed(x),min))[::-1]
        cohort=int(r['utc_year']) if 'utc_year' in r else 2020 if r['group']=='UTC_newyear_2020' else 2025
        fits=set()
        for j in range(1,240):
            if (hi[j-1],lo[j-1])==(a,b) or (hi2[j],lo2[j])==(a,b):
                fits.add((j-10*off+120)%240-120)
        rows.append((sid,off,cohort,fits))
        for d in set(miss)-fits:miss[d][sid]+=1
    q=[]
    for shift,by_site in miss.items():
        lost=sum(by_site.values())
        q.append(dict(shift_minutes=6*shift,days=len(rows),fit=len(rows)-lost,miss=lost,
                   stations_with_misses=len(by_site),miss_after_removing_best_single_site=lost-max(by_site.values(),default=0)))
    write('shift_scan.csv',q)
    details=[]
    for name,f in [('offset',1),('cohort',2),('station',0)]:
        keys=sorted({x[f] for x in rows})
        for level in keys:
            for subset,keep in [('only',True),('exclude',False)]:
                m=[x for x in rows if (x[f]==level)==keep]
                c=Counter(d for x in m for d in x[-1])
                runner=max(c[d] for d in miss if d)
                details.append(dict(group=name,value=level,subset=subset,days=len(m),fit_zero=c[0],
                   best_alternative=runner,gap=c[0]-runner,alternative_minutes='|'.join(str(d*6) for d in miss if d and c[d]==runner)))
    write('shift_blocks.csv',details)
    print('Planned, eligible, extreme mismatch:',len(fixed),eligible,len(rows))
    print('Top scores:',sorted(q,key=lambda x:-x['fit'])[:5])
    print('Minimum sites contributing a miss for any alternative',min(r['stations_with_misses'] for r in q if r['shift_minutes']))
    for t in ['station','cohort','offset']:
        x=[r for r in details if r['subset']=='exclude' and r['group']==t]
        print(t,'unique sites/groups',len(x),'min gap after removal',min(x,key=lambda r:r['gap']))
if __name__=='__main__':main()
