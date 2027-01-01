"""Consequences of taking extrema over daily records, not an audit of monthly products.

Full raw hourly LST/GMT grids and 55 preselected six-minute LST station-months
are disjoint outputs of different scope. Full-month comparison requires every
daily field and a full point grid. A separate 2025 six-minute LST analysis
uses a verified boundary day as a witness and GMT extrema as conditional bounds.
"""
import calendar,collections,csv,datetime as dt,gzip,os
from pathlib import Path
from pointcheck import BASE,RAW,plan,brief,load,day_from_payload,bound
from historical_qa import write

PREP=Path(os.getenv('TIDE_WORK',str(RAW.parent/'processed')))/'by_station'

def number(x):
    if x in ('',None):return None
    v=float(x)
    if not v.is_integer():raise ValueError(x)
    return int(v)

def result(name):
    with (BASE/'results'/name).open(encoding='utf8',newline='') as f:yield from csv.DictReader(f)

def count_days(label):
    y=int(label[:4])
    return (365+calendar.isleap(y)) if len(label)==4 else calendar.monthrange(y,int(label[5:]))[1]

def raw_period(sid,zone,step,label,g,th):
    days=count_days(label)
    if len(g)!=days or len({r['date'] for r in g})!=days:raise ValueError((sid,label,len(g)))
    all_points=sum(int(r['n'])==1440//step for r in g)
    all_both=sum(r['max']!='' and r['min']!='' for r in g)
    ok=(all_points==all_both==days)
    row=dict(station=sid,zone=zone,step=step,period=label,days=days,full_days=all_points,
             paired_days=all_both,eligible=int(ok),all_points_unflagged=int(ok and all(r['clean'] in ('True','1') for r in g)),threshold=th)
    for op,raw,fn,direction in [('max','raw_high',max,1),('min','raw_low',min,-1)]:
        partial=[r for r in g if number(r[op+'_pc'])!=100]
        report=direct=screened=gap=skipgap=day=None
        if ok:
            report=fn(number(r[op]) for r in g)
            direct=fn(number(r[raw]) for r in g)
            day=next(r['date'] for r in g if number(r[raw])==direct)
            screened=fn((number(r[op]) for r in g if number(r[op+'_pc'])==100),default=None)
            gap=direction*(direct-report)
            if screened is not None:skipgap=direction*(direct-screened)
        row.update({op+'_'+k:v for k,v in dict(incomplete=len(partial),direct=direct,first_date=day,
                     reported=report,complete_only=screened,gap_mm=gap,complete_gap_mm=skipgap).items()})
        if op=='max':
            row['reached']=int(direct>=th) if ok else None
            row['lost']=int(report<th<=direct) if ok else None
            row['lost_complete_only']=int(screened<th<=direct) if screened is not None else None
    return row

def hourly(sid,zone,th):
    groups=collections.defaultdict(list)
    with gzip.open(PREP/f'{sid}_h_{zone.lower()}.csv.gz','rt',encoding='utf8') as f:
        for r in csv.DictReader(f):
            groups[r['date'][:7]].append(r)
            groups[r['date'][:4]].append(r)
    for label,g in sorted(groups.items()):yield raw_period(sid,zone,60,label,g,th)

def sentinels(thresholds):
    groups=collections.defaultdict(list)
    for r in result('sentinel_months.csv'):
        groups[r['station'],r['day'][:7]].append(dict(date=r['day'],clean=r['clean'],n=r['nv'],
             raw_high=r['max_actual'],raw_low=r['min_actual'],max=r['max_reported'],min=r['min_reported'],
             max_pc=r['max_pc'],min_pc=r['min_pc']))
    for (sid,label),g in sorted(groups.items()):yield raw_period(sid,'LST',6,label,g,thresholds[sid])


def sparse(sid,offset,th,cross,validation):
    local=brief(RAW/'daily'/f'{sid}_6.json.gz')
    gmt=day_from_payload(load(RAW/'utc'/f'{sid}_6.json.gz'),'6')
    if offset<0:
        extra=day_from_payload(load(RAW/'edge'/f'{sid}_6.json.gz'),'6')
        gmt.update({d:x for d,x in extra.items() if d==dt.date(2026,1,1)})
    all_days=[dt.date(2025,1,1)+dt.timedelta(days=i) for i in range(365)]
    intervals={d:bound(d,offset,6,gmt) for d in all_days}
    for m in range(13):
        label='2025' if not m else f'2025-{m:02d}'
        days=[d for d in all_days if m==0 or d.month==m]
        w=[x for x in cross if x['day'].startswith(label)]
        if len(w)!=(1 if m else 12):raise ValueError((sid,label,len(w)))
        observed=[r for r in w if r['full']=='1']
        if any(local[dt.date.fromisoformat(x['day'])][k][0]!=int(x[k.lower()+'_reported'])
               for x in observed for k in ('Max','Min')):raise ValueError((sid,label,'source mismatch'))
        daily=[local.get(d,{}) for d in days]
        b=[intervals[d] for d in days if intervals[d] is not None]
        paired=sum('Max' in r and 'Min' in r for r in daily)
        ok=(paired==len(days))
        row=dict(station=sid,period=label,days=len(days),threshold=th,paired_days=paired,
                 crossing_days=len(w),full_crossings=len(observed),clean_crossings=sum(r['clean']=='1' for r in observed),
                 bounded_days=len(b))
        for op,raw,fn,direction in [('Max','high',max,1),('Min','low',min,-1)]:
            k=op.lower()
            reported=fn(r[op][0] for r in daily) if ok else None
            witness=fn((int(x[k+'_actual']) for x in observed),default=None)
            wday=next((x['day'] for x in observed if int(x[k+'_actual'])==witness),None)
            gap=max(0,direction*(witness-reported)) if ok and witness is not None else None
            lo=hi=exact=miss=None
            if len(b)==len(days):
                lo=fn(getattr(z,raw+'_lo') for z in b);hi=fn(getattr(z,raw+'_hi') for z in b)
                if lo>hi:raise ValueError((sid,label,k))
                if witness is not None and (witness>hi if direction==1 else witness<lo):
                    raise ValueError((sid,label,k,'outside conditional bounds'))
                ref=validation.get((sid,label))
                if ref and ref['eligible'] and not lo<=ref[k+'_direct']<=hi:
                    raise ValueError((sid,label,k,'sentinel check failed'))
                exact=int(lo==hi)
                if ok:miss=max(0,direction*((lo if direction==1 else hi)-reported))
            row.update({k+'_'+s:v for s,v in dict(reported=reported,witness=witness,date=wday,
                proven_gap_mm=gap,lo=lo,hi=hi,pinned=exact,conditional_gap_mm=miss).items()})
            if k=='max':
                row['lost_witness']=int(reported<th<=witness) if gap is not None else None
                row['lost_bound']=int(reported<th<=lo) if miss is not None else None
        yield row

def main():
    sites=plan()
    th={s['id']:round(1000*s['floodlevels']['nos_minor']) for s in sites}
    valid=list(sentinels(th))
    bykey={(r['station'],r['period']):r for r in valid}
    boundary=collections.defaultdict(list)
    for r in result('boundary_6min.csv'):
        if r['group']=='LST_2025':boundary[r['station']].append(r)
    extra=[]
    for s in sites:
        sid=s['id']
        for zone in ('LST','GMT'):valid.extend(hourly(sid,zone,th[sid]))
        extra.extend(sparse(sid,int(s['timezonecorr']),th[sid],boundary[sid],bykey))
    write('period_points.csv',valid)
    write('period_bounds.csv',extra)
    print(len(valid),'periods,',len(extra),'additional six-minute checks')
if __name__=='__main__':main()
