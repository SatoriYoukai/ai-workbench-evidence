"""Eligibility, calendar month and equal-jurisdiction checks. No refitting."""
import csv,gzip,collections,itertools,math,os,statistics
from pathlib import Path
from collect import BASE,RAW
from historical_qa import write
WORK=Path(os.getenv("TIDE_WORK",str(RAW.parent/"processed")))
def data(name):
    with (BASE/'results'/name).open(encoding='utf8',newline='') as g:return list(csv.DictReader(g))
def km(s,z):
    a,b,c,d=[math.radians(float(x)) for x in (s['lat'],s['lng'],z['lat'],z['lng'])]
    v=math.sin((a-c)*.5)**2+math.cos(a)*math.cos(c)*math.sin((b-d)*.5)**2
    return 12742*math.asin(min(1.,math.sqrt(v)))
def main():
    stations=data('stations.csv')
    train=[s for s in stations if s['holdout']=='False'];test=[s for s in stations if s['holdout']=='True']
    y=data('test_station_year.csv')
    index={(r['station'],r['year']):r for r in y}
    names=[n.removesuffix('_squared') for n in y[0] if n.endswith('_squared')]
    grid=[];far={}
    for s in test:
        dist,near=min((km(s,z),z['id']) for z in train)
        sid=s['id'];far[sid]=dist
        for year in range(2022,2026):
            row=index.get((sid,str(year)))
            grid.append(dict(station=sid,state=s['state'],year=year,nearest_development_station=near,
                   distance_km=round(dist,4),days=int(row['days']) if row else 0,
                   eligible=int(bool(row and row['eligible']=='True')),
                   reason=('included' if row['eligible']=='True' else 'below_90pct') if row else 'no_eligible_day'))
    write('holdout_eligibility.csv',grid)
    z=[r for r in y if r['holdout']==r['eligible']=='True']
    stats=[]
    for k,rows in [('all',z),('nearest_at_least_50km',[r for r in z if far[r['station']]>=50]),
                   ('nearest_at_least_100km',[r for r in z if far[r['station']]>=100])]:
        for m in names:
            errors=collections.defaultdict(list)
            for r in rows:errors[r['state']].append(abs(float(r[m])-int(r['actual'])))
            stats.append(dict(subset=k,method=m,station_years=len(rows),stations=len(set(r['station'] for r in rows)),
                   states=len(errors),days=sum(int(r['days']) for r in rows),events=sum(int(r['actual']) for r in rows),
                   station_year_MAE=round(statistics.mean(itertools.chain.from_iterable(errors.values())),9),
                   equal_state_MAE=round(statistics.mean(statistics.mean(a) for a in errors.values()),9)))
    write('holdout_balance.csv',stats)
    monthly=collections.defaultdict(collections.Counter)
    for s in stations:
        with gzip.open(WORK/'by_station'/(s['id']+'_model.csv.gz'),'rt',encoding='utf8') as g:
            for r in csv.DictReader(g):
                if r['pair']!='True':continue
                m=int(r['date'][5:7]);t=int(r['threshold'])
                a=float(r['day_h'])>=t;b=float(r['truth'])>=t
                gmt=monthly[m]
                gmt['days']+=1;gmt['hour']+=a;gmt['six']+=b
                gmt['six_only']+=b and not a;gmt['hour_only']+=a and not b
    totals=sum(monthly.values(),collections.Counter())
    out=[]
    for k,groups in [('month',{str(i):[i] for i in range(1,13)}),
                     ('season',{'DJF':[12,1,2],'MAM':[3,4,5],'JJA':[6,7,8],'SON':[9,10,11]})]:
        for g,ms in groups.items():
            count={c:sum(monthly[m][c] for m in ms) for c in ('days','hour','six','six_only','hour_only')}
            out.append(dict(block=k,levels=g,**count,share=round(count['six_only']/count['six'],9),
                     share_if_removed=round((totals['six_only']-count['six_only'])/(totals['six']-count['six']),9)))
    write('sampling_months.csv',out)
if __name__=='__main__':main()
