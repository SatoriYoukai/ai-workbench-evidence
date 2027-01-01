"""Surface candidate LST daily records whose peak and trough both fit one UTC piece.

A signature is not evidence of erroneous data by itself. A real outage can
produce it too. Verification uses independently retrieved 240-slot grids.
"""
from pointcheck import *
from historical_qa import write
import calendar,collections
def signatures():
    counts=[];hits=[]
    for s in plan():
        sid=s['id'];off=int(s['timezonecorr']);th=round(s['floodlevels']['nos_minor']*1000)
        cut=(off%24)*60;front=cut*100//1440;back=(1440-cut)*100//1440
        for y in (1996,2006,2016):
            path=RAW/'control'/f'{sid}_{y}.json.gz' if y<2016 else RAW/'daily'/f'{sid}_6.json.gz'
            q=brief(path)
            ct=collections.defaultdict(collections.Counter)
            d=dt.date(y,1,1)
            while d<dt.date(y+10,1,1):
                a=q.get(d,{});top=a.get('Max');low=a.get('Min')
                edge=d.day==(calendar.monthrange(d.year,d.month)[1] if off<0 else 1)
                z=ct[(d.year,int(edge))]
                z['calendar_days']+=1
                if top and low:
                    z['available']+=1
                    if top[2]<100 or low[2]<100:z['partial']+=1
                    A=top[2]==low[2]==front and max(top[1],low[1])<cut
                    B=top[2]==low[2]==back and min(top[1],low[1])>=cut
                    if A or B:
                        mode='early' if A else 'late'
                        z[mode]+=1
                        hits.append(dict(station=sid,day=d.isoformat(),offset=off,crossing=int(edge),
                              mode=mode,pc=top[2],high=top[0],high_time=top[1],high_flag=top[3],
                              low=low[0],low_time=low[1],low_flag=low[3],threshold=th))
                d+=dt.timedelta(days=1)
            for (year,edge),z in ct.items():
                counts.append(dict(station=sid,year=year,crossing=edge,**{k:z[k] for k in ('calendar_days','available','partial','early','late')}))
    write('signature_inventory.csv',counts)
    write('signature_candidates.csv',hits)
    print('Candidates',len(hits))
    print(collections.Counter((r['day'][:4],r['crossing'],r['mode']) for r in hits))
if __name__=='__main__':signatures()
