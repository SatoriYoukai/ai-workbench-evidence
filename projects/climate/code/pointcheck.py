"""Independent local-date raw point checks; no daily field fills raw observations."""
import csv, io, gzip, datetime as dt, math, json, argparse
from collections import defaultdict
from pathlib import Path
from collect import RAW,BASE,plan
from collect_check import check_ids
from collect_boundaries import which
from certify import bound,day_from_payload
def load(p):
    with gzip.open(p,'rt',encoding='utf8') as file:return json.load(file)
def brief(path,kind='6'):
    j=load(path)
    suf={'6':'6Min','h':'Hourly'}[kind]
    out=defaultdict(dict)
    for z in j.get('data',[]):
        for op in ('Min','Max'):
            for r in z.get('daily'+op+suf,[]):
                d=dt.date.fromisoformat(r['date'+suf])
                if op in out[d]:raise ValueError((path,'duplicate',d))
                t=dt.time.fromisoformat(r['time'+suf])
                out[d][op]=(round(1000*r['value'+suf]),t.hour*60+t.minute,
                            int(r['pcComplete'+suf]),int(r['flag'+suf]))
    return out
def raw_rows(b,day):
    """Map an LST water_level CSV onto its 240 explicit six-minute slots."""
    grid=[None]*240
    seen=set()
    counts=dict(unverified=0,inferred=0,other_flags=0,missing_values=0)
    records=csv.reader(io.StringIO(b.decode('utf8')),skipinitialspace=True)
    header=next(records,[])
    if 'No data' in ','.join(header):return grid,counts
    if len(header)!=8 or header[:3]!=['Date Time','Water Level','Sigma']:raise ValueError('unexpected CSV header '+repr(header))
    for row in records:
        if not row or not row[0].startswith(day.isoformat()+' '):continue
        time=dt.time.fromisoformat(row[0][11:])
        if time.minute%6!=0 or time.second or time.microsecond or time.tzinfo is not None:raise ValueError(row)
        k=time.hour*10+time.minute//6
        if k in seen:raise ValueError("duplicate time")
        seen.add(k)
        if not row[1].strip() or row[1].strip()=='-':
            counts['missing_values']+=1;continue
        if row[-1].strip()!='v':counts['unverified']+=1;continue
        grid[k]=round(float(row[1])*1000)
        counts['inferred']+=int(row[3].strip()!='0')
        counts['other_flags']+=int(any(x.strip()!='0' for x in row[4:7]))
    return grid,counts
def get_data(sid,day):
    path=RAW/'water'/f'{sid}_{day:%Y%m}.csv.gz'
    if not path.exists():path=RAW/'boundary'/f'{sid}_{day:%Y%m%d}.csv.gz'
    if not path.exists():
        if path.with_suffix('.meta.json').exists():raise FileNotFoundError(f'Damaged archive: {path}')
        return ([None]*240,dict(unverified=None,inferred=None,other_flags=None,missing_values=None)),path,None
    with gzip.open(path,'rb') as f:b=f.read()
    return raw_rows(b,day),path,len(b)
def day_groups(station):
    offset=int(station['timezonecorr'])
    yield 'UTC_newyear_2020',dt.date(2019,12,31) if offset<0 else dt.date(2020,1,1)
    if offset<0:yield 'LST_Dec2024',dt.date(2024,12,31)
    for m in range(1,13):yield 'LST_2025',which(offset,2025,m)
def trace(op,series,stamp,offset):
    func=max if op=='Max' else min
    n=10*(offset%24)
    name=op.lower()
    out={f'{name}_{z}':None for z in ('reported','minute','pc','flag','early','late','actual','error','early_match','late_match','attained')}
    if stamp:
        value,t,pc,flag=stamp
        out.update({name+'_reported':value,name+'_minute':t,name+'_pc':pc,name+'_flag':flag})
    if None in series:return out
    early,late=func(series[:n]),func(series[n:])
    true=func(series)
    out.update({name+'_early':early,name+'_late':late,name+'_actual':true})
    if stamp:
        attained=0<=t<1440 and t%6==0 and series[t//6]==value
        out.update({name+'_error':value-true,
                    name+'_early_match':int(attained and t//6<n and value==early and pc==n*100//240),
                    name+'_late_match':int(attained and t//6>=n and value==late and pc==(240-n)*100//240),
                    name+'_attained':int(attained)})
    return out
def station_audit(s):
    sid=s['id'];offset=int(s['timezonecorr'])
    th=round(1000*s['floodlevels']['nos_minor'])
    lt=brief(RAW/'daily'/f'{sid}_6.json.gz')
    gt=day_from_payload(load(RAW/'utc'/f'{sid}_6.json.gz'),'6')
    if offset<0:
        # The isolated GMT request pads the final LST date for negative
        # offsets. Only this one GMT date enters the ten-year series.
        path=RAW/'edge'/f'{sid}_6.json.gz'
        target=dt.date(2026,1,1)
        gt.update({d:z for d,z in day_from_payload(load(path),'6').items() if d==target})
    rows=[]
    for group,day in day_groups(s):
        (v,counts),path,nbytes=get_data(sid,day)
        full=None not in v
        clean=full and not any(counts.values())
        row=dict(station=sid,day=day.isoformat(),group=group,offset=offset,threshold=th,
                 file=path.relative_to(RAW).as_posix(),file_bytes=nbytes,response=int(nbytes is not None),
                 nv=240-v.count(None) if nbytes is not None else None,**counts,full=int(full),clean=int(clean))
        for op in ('Max','Min'):row.update(trace(op,v,lt.get(day,{}).get(op),offset))
        b=bound(day,offset,6,gt)
        row.update(low_lo=None,low_hi=None,high_lo=None,high_hi=None,decided=0,decision=None,
                   valid_interval=None,max_identified=None,min_identified=None,bad_decision=None,
                   true_event=None,summary_event=None,hour_event=None,n_phases=None,n_hits=None,
                   phase_longest_run=None)
        if b is not None:
            decision=b.reaches(th)
            row.update(low_lo=b.low_lo,low_hi=b.low_hi,high_lo=b.high_lo,high_hi=b.high_hi,
                       max_identified=int(b.high_lo==b.high_hi),min_identified=int(b.low_lo==b.low_hi),
                       decided=int(decision is not None),decision=None if decision is None else int(decision))
            if full:
                row['valid_interval']=int(b.contains(min(v),max(v)))
                if decision is not None:row['bad_decision']=int(decision!=(max(v)>=th))
        if full:
            row['true_event']=int(max(v)>=th)
            row['hour_event']=int(max(v[::10])>=th)
            row['n_phases']=sum(max(v[i::10])>=th for i in range(10))
            row['n_hits']=sum(x>=th for x in v)
            runs=''.join('1' if x>=th else '0' for x in v).split('0')
            row['phase_longest_run']=max(map(len,runs))
        if row['max_reported'] is not None:row['summary_event']=int(row['max_reported']>=th)
        rows.append(row)
    return rows
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--ready',action='store_true')
    args=p.parse_args()
    rows=[]
    for s in plan():
        try:rows.extend(station_audit(s))
        except FileNotFoundError:
            if args.ready:continue
            raise
    if not rows: raise RuntimeError("no complete station packets")
    path=BASE/'results'/('boundary_pilot.csv' if args.ready else 'boundary_6min.csv')
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
    print(path,len(rows))
if __name__=='__main__':main()
