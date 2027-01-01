"""Independent enumeration of each possible width and joint UTC cut shift.
Accepts integer-millimetre observations from cohort.py. It neither calls its
window routine nor uses its computed windows to choose any feasible interval.
"""
from collections import Counter
from pathlib import Path
import csv
N=240
HOME=Path(__file__).resolve().parent
def require(ok,why):
    if not ok: raise ValueError(why)
def enumerate_steps(x,observation,func):
    percent,value,position=observation
    possible=set()
    for width in range(1,N+1):
        if 100*width//N!=percent:continue
        for start in range(N+1-width):
            if not start<=position<start+width:continue
            if x[position]!=value:continue
            if func(x[start:start+width])==value:possible.add((start,start+width))
    return possible
def edges(w):
    return {b for a,b in w if a==0 and b<N}|{a for a,b in w if a>0 and b==N}
def run(x,obs,r):
    require(len(x)==N,'grid')
    a=enumerate_steps(x,obs['Max'],max)
    b=enumerate_steps(x,obs['Min'],min)
    c=a&b
    require((len(a),len(b),len(c))==(r['max_windows'],r['min_windows'],r['joint_windows']),'counts')
    require((str(min(c)),str(max(c)))==(r['joint_first'],r['joint_last']),'endpoints')
    if (0,N) in c:
        require(r['joint_fit']=='full' and len(c)==1,'full only')
        return None
    k=r['offset']*10%N
    u=edges(c)
    require(k in u,'UTC split not present')
    require(((0,k) in c)==(r['joint_fit']=='before') and ((k,N) in c)==(r['joint_fit']=='after'),'segment')
    require(len(u)==r['prefix_suffix_candidates'],'edge windows')
    centered=lambda t:(t+N//2)%N-N//2
    shifts={centered(j-k) for j in u}
    no_observation={centered(j-k) for j in range(1,N) if any(100*h//N==r['max_pc']==r['min_pc'] for h in (j,N-j))}
    require(shifts<=no_observation,'pc-only failed')
    return {'station':r['station'],'date':r['date'],'group':r['group'],'offset':r['offset'],
            'segment':r['joint_fit'],'windows':len(c),'fit_shifts':shifts,'pc_only_shifts':no_observation}

def finish(items):
    items=[i for i in items if i]
    def show(z):return ' '.join(str(n) for n in sorted(z))
    def scan(rows,tag):
        counts=Counter(a for i in rows for a in i['fit_shifts'])
        scores={d:counts[d] for d in range(-120,120) if d}
        runners=max(scores.values())
        common=set.intersection(*(i['fit_shifts'] for i in rows))
        percent=set.intersection(*(i['pc_only_shifts'] for i in rows))
        return dict(group=tag,days=len(rows),unique_any=sum(i['windows']==1 for i in rows),unique_edge=sum(len(i['fit_shifts'])==1 for i in rows),matching_shifts=show(common),matching_pc_only=show(percent),best_other_shifts=show({j for j in scores if scores[j]==runners}),best_other_fits=runners,at_minus_one=counts[-1],at_plus_one=counts[1])
    out=[scan(items,'all')]
    for field in ('group','offset'):
        for v in sorted({r[field] for r in items}):
            out.append(scan([i for i in items if i[field]==v],field+'='+str(v)))
    for name,rows in [('cuts',out),('partial',[dict(i,fit_shifts=show(i['fit_shifts']),pc_only_shifts=show(i['pc_only_shifts'])) for i in items])]:
        with (HOME/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('Joint UTC shifts in six-minute units:',out[0])

