"""Substitution/deletion stress test using only reported and observed heights.

Allow each station day to choose a prefix, a suffix, or the complete day.
For each candidate shift, compute the least maximum absolute endpoint error.
No reported times or completeness percentages enter the comparison.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cohort import *
N=240
def evaluate(x,h,l,k):
    # Prefix/suffix extrema for every nonempty interval touching a day edge.
    def accum(f):
        return [None]+list(itertools.accumulate(x,f)),list(itertools.accumulate(reversed(x),f))[::-1]+[None]
    ph,sh=accum(max);pl,sl=accum(min)
    scores={0:max(abs(h-max(x)),abs(l-min(x)))}
    for cut in range(1,N):
        p=max(abs(h-ph[cut]),abs(l-pl[cut]))
        s=max(abs(h-sh[cut]),abs(l-sl[cut]))
        scores[cut]=min(p,s,scores[0])
    return [scores[(i+k)%N] for i in range(-120,120)]
def main():
    with (HOME/'timing_days.csv').open(encoding='utf8') as f:rows=list(csv.DictReader(f))
    expected=json.loads((HOME/'inputs.json').read_bytes())
    scores=[];station_ids=[];coverage=[]
    for r in rows:
        sid=r['station'];d=r['date'];off=int(r['offset'])
        tag=d.replace('-','')
        file='boundary/'+sid+'_'+tag+'.csv'
        if file not in expected:file='water/'+sid+'_'+tag[:6]+'.csv'
        raw=read(file,sid,d)
        check(digest(raw)==expected[file],(sid,d,'source no longer matches cohort'))
        x=points(raw,d,6)
        h=int(r['high_mm']);l=int(r['low_mm'])
        check(h!=max(x) or l!=min(x),(sid,d))
        v=evaluate(x,h,l,off*10)
        check([i-120 for i,t in enumerate(v) if not t]==list(map(int,r['values'].split())),(sid,d,'independent zero-loss test'))
        scores.append(v)
        station_ids.append(sid)
        coverage.append(sid+':'+d)
    levels=[0,1,2,5,10,20,50,100,200,500]
    detail=[]
    for shift,col in enumerate(zip(*scores),start=-120):
        row=dict(steps=shift,minutes=6*shift,worst_mm=max(col),witness=coverage[col.index(max(col))])
        for e in levels:
            idx=[i for i,z in enumerate(col) if z>e]
            row['bad_days_'+str(e)]=len(idx)
            row['bad_stations_'+str(e)]=len({station_ids[i] for i in idx})
        detail.append(row)
    with (HOME/'perturbed_shifts.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(detail[0]));w.writeheader();w.writerows(detail)
    alt=[r for r in detail if r['steps']]
    best=min(alt,key=lambda r:r['worst_mm'])
    print(len(rows),'station days at',len(set(station_ids)),'stations with at least one mismatch')
    print('Smallest maximum error among all nonzero shifts (mm):',best['worst_mm'],'at',best['minutes'],'minutes, e.g.',best['witness'])
    compact=[]
    for e in levels:
        d=dict(tolerance_mm=e)
        for count in ['days','stations']:
            key='bad_'+count+'_'+str(e)
            m=min(r[key] for r in alt)
            d['least_incompatible_'+count]=m
            d['alternative_minutes_'+count]=' '.join(str(r['minutes']) for r in alt if r[key]==m)
        print(d)
        compact.append(d)
    with (HOME/'perturbed_summary.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(compact[0]));w.writeheader();w.writerows(compact)
if __name__=='__main__':main()

