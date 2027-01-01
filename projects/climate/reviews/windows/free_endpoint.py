"""Search for one common UTC endpoint of otherwise arbitrary local-day windows.
No use of published percentages, occurrence times or assumed day-edge truncation.
The windows themselves remain inside one local-standard day, with no wrap.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cohort import *
N=240
def ends(x,h,l,e):
    # Each feasible ending slot has a longest suffix within the enlarged range.
    upper=lower=False
    for stop,v in enumerate(x,1):
        if not l-e<=v<=h+e:
            upper=lower=False
            continue
        upper|=v>=h-e
        lower|=v<=l+e
        if upper and lower: yield stop
def boundaries(x,h,l,e):
    return {N-t for t in ends(reversed(x),h,l,e)}|{t%N for t in ends(x,h,l,e)}
def brute(x,h,l,e):
    out=set()
    for a in range(N):
        u=v=x[a]
        for j in range(a,N):
            u=max(u,x[j]);v=min(v,x[j])
            if abs(u-h)<=e and abs(v-l)<=e:
                out.add(a);out.add((j+1)%N)
    return out
def show(v):return ' '.join(str(t) for t in sorted(v))
def signed(t):return (t+120)%N-120
def main():
    with (HOME/'timing_days.csv').open(encoding='utf8') as f:rows=list(csv.DictReader(f))
    expected=json.loads((HOME/'inputs.json').read_bytes())
    levels=(0,1,2,5,10,20,50,100,131,132)
    stations=set();tests=0
    for i,row in enumerate(rows):
        sid=row['station'];off=int(row['offset']);d=row['date']
        stations.add(sid)
        tag=d.replace('-','')
        src='boundary/'+sid+'_'+tag+'.csv'
        if src not in expected:src='water/'+sid+'_'+tag[:6]+'.csv'
        raw=read(src,sid,d)
        check(digest(raw)==expected[src],(sid,d,src))
        x=points(raw,d,6)
        h=int(row['high_mm']);l=int(row['low_mm'])
        choices={}
        for e in levels:
            supports=boundaries(x,h,l,e)
            if (i%80==0 and e in (0,10)) or (sid=='8410140' and d=='2025-02-28'):
                check(supports==brute(x,h,l,e),(sid,d,'brute'));tests+=1
            choices[e]={signed(c-10*off) for c in supports}
            check({0,signed(-10*off)}<=choices[e],(sid,d,'known phases'))
        row['allowed']=choices
    print('Days:',len(rows),'stations:',len(stations),'brute-force cross-checks:',tests)
    out=[]
    def report(tag,records,e):
        counts=Counter(t for r in records for t in r['allowed'][e])
        ids={r['station'] for r in records}
        agreed=set.intersection(*(r['allowed'][e] for r in records))
        alt=[i for i in range(-120,120) if i]
        n=max(counts[i] for i in alt)
        most={i for i in alt if counts[i]==n}
        blocked=min(len({r['station'] for r in records if i not in r['allowed'][e]}) for i in alt)
        out.append(dict(group=tag,tolerance_mm=e,days=len(records),stations=len(ids),shifts=show(agreed),best_alt_fits=n,best_alt_shifts=show(most),least_bad_stations=blocked))
    for e in levels:report('all',rows,e)
    for key in ('group','offset'):
        for value in sorted({r[key] for r in rows}):report(key+'='+value,[r for r in rows if r[key]==value],0)
    for line in out[:len(levels)]:print(line)
    days=[dict(station=r['station'],date=r['date'],offset=r['offset'],exact_shifts=show(r['allowed'][0])) for r in rows]
    for key,records in [('free_endpoint',out),('free_endpoint_days',days)]:
        with (HOME/(key+'.csv')).open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
if __name__=='__main__':main()

