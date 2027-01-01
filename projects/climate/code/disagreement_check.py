"""Direct point verification of all GMT classification disagreements.

Each request includes the following midnight. All ten hourly phases are
counterfactual samplings of the same verified six-minute grid.
"""
from pointcheck import *
import collect as c
from historical_qa import write
def dayquery(sid,d):
    name=f'disagree/{sid}_{d:%Y%m%d}.csv'
    url=c.query(sid,'water_level',f'{d:%Y%m%d}',f'{d+dt.timedelta(days=1):%Y%m%d}',fmt='csv',zone='gmt')
    return name,url
def disagreements():
    with (BASE/'results'/'threshold_disagreements.csv').open('r',encoding='utf8') as f:
        yield from csv.DictReader(f)
def get():
    jobs=[dayquery(a['station'],dt.date.fromisoformat(a['date'])) for a in disagreements()]
    print(len(jobs),'requests',flush=True)
    c.run_jobs(jobs,1)
def analyze():
    rows=[];by_station=defaultdict(list)
    stations=c.plan()
    for row in disagreements():by_station[row['station']].append(row)
    for sid,items in by_station.items():
        # Rebuild every UTC hourly sample from the saved LST point record.
        s=next(x for x in stations if x['id']==sid)
        offset=dt.timedelta(hours=int(s['timezonecorr']))
        hour={}
        for y in range(2016,2026):
            with gzip.open(RAW/'hourly'/f'{sid}_{y}.csv.gz','rt',encoding='utf8') as f:
                r=csv.reader(f,skipinitialspace=True);next(r,None)
                for a in r:
                    if len(a)!=5 or not a[1].strip() or a[1].strip()=='-':continue
                    t=dt.datetime.fromisoformat(a[0])-offset
                    if t in hour:raise ValueError("duplicate raw UTC hour")
                    hour[t]=(round(1000*float(a[1])),a[3]=='0' and a[4]=='0')
        for a in items:
            day=dt.date.fromisoformat(a['date'])
            name,url=dayquery(sid,day)
            path=RAW/(name+'.gz')
            if path.exists():
                raw=gzip.decompress(path.read_bytes())
                v,counts=raw_rows(raw,day)
                follow,nextflags=raw_rows(raw,day+dt.timedelta(days=1))
            else:
                v=follow=[None]*240
                counts=dict(unverified=None,inferred=None,other_flags=None,missing_values=None)
            threshold=int(a['threshold']);t0=dt.datetime.combine(day,dt.time())
            stamps=[hour.get(t0+dt.timedelta(hours=i),(None,False)) for i in range(24)]
            raw_h=[x[0] for x in stamps]
            full=None not in v
            hfull=None not in raw_h
            out={k:a[k] for k in ['station','date','threshold','day_h','truth','model_ok','spline','linear','six_only','hour_only']}
            out.update(response=int(path.exists()),n6=240-v.count(None) if path.exists() else None,nh=24-raw_h.count(None),**counts,
                       hour_clean=int(all(z[1] for z in stamps)),raw_high=None,raw_onhour=None,raw_hourly=None,
                       exact_onhour=None,largest_grid_delta=None,all_6_clean=int(full and not any(counts.values())),
                       six_daily_agrees=None,hour_daily_agrees=None,actual_sampling_flip=None,hit_phases=None,
                       hit_slots=None,longest=None,first_minute=None,last_minute=None,
                       hit_runs=None,hits_midnight=None,hits_2354=None,continued=None,isolated_from_midnight=None,
                       following_midnight_clean=None,following_hour_flagfree=None,midnight_values_equal=None)
            if hfull:
                out.update(raw_hourly=max(raw_h),hour_daily_agrees=int(max(raw_h)==float(a['day_h'])))
            if full:
                hits=[i for i,x in enumerate(v) if x>=threshold]
                runs=''.join('1' if x>=threshold else '0' for x in v).split('0')
                longest=max(map(len,runs))
                out.update(raw_high=max(v),raw_onhour=max(v[::10]),
                           six_daily_agrees=int(max(v)==float(a['truth'])),
                           actual_sampling_flip=int(max(v[::10])<threshold<=max(v)),
                           hit_slots=len(hits),longest=longest,hit_runs=sum(bool(x) for x in runs),
                           first_minute=6*hits[0] if hits else None,last_minute=6*hits[-1] if hits else None,
                           hit_phases=sum(max(v[i::10])>=threshold for i in range(10)),
                           hits_2354=int(v[-1]>=threshold))
                if hfull:
                    out.update(exact_onhour=int(v[::10]==raw_h),largest_grid_delta=max(abs(x-y) for x,y in zip(v[::10],raw_h)))
                if follow[0] is not None:
                    end=int(follow[0]>=threshold)
                    midnight=t0+dt.timedelta(days=1)
                    hh=hour.get(midnight)
                    key=midnight.strftime('%Y-%m-%d %H:%M')
                    fields=next(t for t in csv.reader(io.StringIO(raw.decode('utf8')),skipinitialspace=True)
                                if t and t[0]==key)
                    out.update(hits_midnight=end,continued=int(end and v[-1]>=threshold),
                               following_midnight_clean=int(all(x.strip()=='0' for x in fields[3:7])),
                               following_hour_flagfree=int(hh[1]) if hh else None,
                               midnight_values_equal=int(follow[0]==hh[0]) if hh else None,
                               isolated_from_midnight=int(not (end and v[-1]>=threshold)))
            rows.append(out)
    write('phase_checks.csv',rows)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['get','analyze']);args=p.parse_args()
    if args.mode=='get':get()
    else:analyze()
