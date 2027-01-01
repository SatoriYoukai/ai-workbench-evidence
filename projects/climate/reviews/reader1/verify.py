"""Run offline with python -B. No source imports, model-score tuning or network.
Uses original NOAA daily downloads, fourteen sampled station years of hourly
data, existing model inputs, and the public result tables.
"""
import os
for v in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[v]='1'
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import csv, gzip, io, json, sys
import numpy as np
import pandas as pd
import scipy, sklearn
from scipy.interpolate import make_interp_spline
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
R=ROOT/'results'
RAW=Path(os.getenv('TIDE_RAW',str(ROOT/'raw')))
WORK=Path(os.getenv('TIDE_WORK',str(ROOT/'processed')))
SPLIT=set('PA DE NC AL TX OR WA PR'.split())
SAMPLE=(('8518750',2025),('1630000',2025),('1820000',2025),('1611400',2024),
        ('8545240',2024),('8551762',2025),('8651370',2022),('8735391',2020),
        ('8771450',2023),('9435380',2023),('9447130',2025),('9755371',2022),
        ('1770000',2016),('8594900',2025))
META={}
def download(path,**params):
    src=RAW/(path+'.gz')
    m=json.loads((RAW/(path+'.meta.json')).read_text(encoding='utf-8'))
    b=gzip.decompress(src.read_bytes())
    assert sha256(b).hexdigest()==m['sha256'] and len(b)==m['bytes'],path
    q=parse_qs(urlsplit(m['url']).query)
    assert all(q[k]==[v] for k,v in params.items()),(path,q,params)
    META[path]=m['sha256']
    return b
def mm(x):
    z=Decimal(str(x))*1000
    assert z==int(z)
    return int(z)
def stations():
    obj=json.loads(download('stations.json',units='metric',type='waterlevels'))
    a={s['id']:s for s in obj['stations'] if s['tidal'] and s['HTFhistorical'] and
        (s.get('floodlevels') or {}).get('nos_minor') is not None}
    b=pd.read_csv(R/'stations.csv',dtype={'id':str}).set_index('id')
    assert len(obj['stations'])==302 and len(a)==133 and set(a)==set(b.index)
    for sid,s in a.items():
        row=b.loc[sid]
        assert s['timezonecorr']==row.offset and s['state']==row.state
        assert row.nos_minor==mm(s['floodlevels']['nos_minor'])
        assert row.holdout==(s['state'] in SPLIT)
    assert b.holdout.sum()==40
    return b
def daily(sid,zone,tag,both=False):
    suf='6Min' if tag=='6' else 'Hourly'
    params=dict(product='daily_max_min',time_zone=zone,units='metric',datum='STND',
                station=sid,begin_date='20160101',end_date='20251231')
    if tag=='6':params['interval']='6'
    folder='utc' if zone=='gmt' else 'daily'
    j=json.loads(download(f'{folder}/{sid}_{tag}.json',**params),parse_float=Decimal)
    assert j['metadata']['id']==sid
    values={}
    for k in (('Max','Min') if both else ('Max',)):
        recs,=[block['daily'+k+suf] for block in j['data'] if 'daily'+k+suf in block]
        vals={}
        for row in recs:
            day=row['date'+suf]
            assert '2016-01-01'<=day<='2025-12-31' and day not in vals
            h,m=map(int,row['time'+suf].split(':'))
            assert 0<=h<24 and 0<=m<60 and m%(6 if tag=='6' else 60)==0
            vals[day]=(mm(row['value'+suf]),int(row['pcComplete'+suf]),int(row['flag'+suf]),h*60+m)
        values[k]=vals
    return values

def year_sample(sid,y,info,model,hour_utc):
    offset=int(info.offset)
    start=datetime(y,1,1)
    length=(datetime(y+1,1,1)-start).days
    lst=daily(sid,'lst','h',True)
    idx=pd.date_range(start,periods=length*24,freq='h').to_pydatetime()
    stamps={}
    adjacent=[y-1,y] if offset<0 else [y,y+1]
    for year in adjacent:
        if not 2016<=year<=2025:continue
        b=download(f'hourly/{sid}_{year}.csv',station=sid,time_zone='lst',units='metric',
                   datum='STND',product='hourly_height',begin_date=f'{year}0101',end_date=f'{year}1231')
        if b'No data' in b[:150]:continue
        rows=csv.reader(io.StringIO(b.decode()),skipinitialspace=True)
        assert [k.strip() for k in next(rows)]==['Date Time','Water Level','Sigma','I','L']
        for stamp,value,sigma,i,l in rows:
            if value.strip() in ('','-'):continue
            t=datetime.fromisoformat(stamp)
            assert t not in stamps and t.minute==0
            stamps[t]=(mm(value),i.strip()=='0' and l.strip()=='0')
    x=np.array([stamps.get(t,(np.nan,False)) for t in idx])
    g=np.array([stamps.get(t+timedelta(hours=offset),(np.nan,False)) for t in idx])
    h=g[:,0].astype(float)
    h[g[:,1]==0]=np.nan
    # B-spline basis uses the same not-a-knot condition independently of CubicSpline.
    spline=np.full(length,np.nan)
    ix=np.flatnonzero(np.isfinite(h))
    for block in np.split(ix,np.flatnonzero(np.diff(ix)>1)+1):
        if len(block)<25:continue
        a=(block[0]+23)//24
        z=block[-1]//24
        if a>=z:continue
        pred=make_interp_spline(block,h[block],k=3)(np.arange(a*240,z*240)/10)
        spline[a:z]=pred.reshape(z-a,240).max(axis=1)
    annual=model[model.date.str.startswith(str(y))]
    assert np.allclose(annual.spline,spline,rtol=0,atol=1e-6,equal_nan=True)
    stats=Counter()
    for i,t in enumerate(idx[::24]):
        k=str(t.date())
        v=x[24*i:24*i+24,0]
        u=g[24*i:24*i+24,0]
        row=annual.iloc[i]
        ok=bool(np.isfinite(h[24*i:24*i+25]).all() and i<length-1)
        assert row.model_ok==bool(ok and row.pair and row.day_h==max(u))
        if np.isfinite(u).all():
            assert hour_utc[k][0]==max(u) and hour_utc[k][1]==100
            stats['gmt']+=1
        if not np.isfinite(v).all():continue
        stats['lst']+=1
        cut=offset%24
        wrong=partial=False
        for key,op in [('Max',max),('Min',min)]:
            val,pc,flag,minute=lst[key][k]
            assert v[minute//60]==val
            if pc!=100:
                partial=True
                assert (t+timedelta(hours=cut-offset)).day==1
                slab=v[:cut] if minute//60<cut else v[cut:]
                assert op(slab)==val and 100*len(slab)//24==pc
            else:assert val==op(v)
            wrong |= op(v)!=val
        stats['wrong']+=wrong
        stats['partial']+=partial
        stats['false_low']+=int(lst['Max'][k][0]<info.nos_minor<=max(v))
    stats.update({'model':int(annual.model_ok.sum()),'station':int(sid),'year':y})
    return dict(stats)

def benchmark(info):
    annual=pd.read_csv(R/'annual_counts.csv',dtype={'station':str}).set_index(['station','year'])
    monthly=np.zeros((12,5),dtype=np.int64)
    shift_totals=Counter()
    reverse=[];flips=[];sample=[];pack=[]
    for sid,s in info.iterrows():
        h=daily(sid,'gmt','h')['Max']
        q=daily(sid,'gmt','6')['Max']
        th=int(s.nos_minor)
        pairs={d:(h[d][0],q[d][0]) for d in h.keys() & q.keys() if h[d][1:3]==q[d][1:3]==(100,0)}
        m=pd.read_csv(WORK/'by_station'/f'{sid}_model.csv.gz')
        assert len(m)==3653 and m.date.is_unique and set(m[m.pair].date)==set(pairs)
        assert (m.threshold==th).all() and not m.loc[m.date.str.endswith('12-31'),'model_ok'].any()
        u=m[m.pair]
        assert all(pairs[dt]==(a,b) for dt,a,b in zip(u.date,u.day_h,u.truth))
        tally={y:np.zeros(5,dtype=np.int64) for y in range(2016,2026)}
        for d,(a,b) in pairs.items():
            t=date.fromisoformat(d)
            vec=(1,int(a>=th),int(b>=th),int(a<th<=b),int(b<th<=a))
            tally[t.year]+=vec
            monthly[t.month-1]+=vec
            if b<a: reverse.append((sid,d,a,b,th))
            if (a>=th)!=(b>=th):flips.append((sid,d,a,b))
        for year,count in tally.items():
            assert tuple(annual.loc[(sid,year),['days','hour','six','six_only','hour_only']])==tuple(count)
        for j in (-50,-20,-10,0,1,10,20,50):
            shift_totals[(j,'six')]+=int((u.truth>=th+j).sum())
            shift_totals[(j,'six_only')]+=int(((u.truth>=th+j)&(u.day_h<th+j)).sum())
        for station,y in SAMPLE:
            if station==sid:sample.append(year_sample(sid,y,s,m,h))
        v=m[m.model_ok].copy()
        v['station']=sid;v['group']=s.holdout;v['year']=v.date.str[:4].astype(int)
        pack.append(v)
    flips0=pd.read_csv(R/'threshold_disagreements.csv',dtype={'station':str})
    assert sorted(flips)==sorted(zip(flips0.station,flips0.date,flips0.day_h,flips0.truth))
    print('GMT totals',monthly.sum(0).tolist(),'reverse values',sorted(reverse))
    print('Monthly rows [month, paired, hour, six, six only, hour only, six only / six]')
    for n,v in enumerate(monthly,1):print(n,*v,round(v[3]/v[2],6))
    rm=monthly.sum(0)-monthly
    print('Omit one month (pooled across years) range',min(rm[:,3]/rm[:,2]),max(rm[:,3]/rm[:,2]))
    scores=pd.read_csv(R/'sampling_sensitivity.csv').set_index('scenario')
    for (k,col),count in shift_totals.items():
        name=f'offset_{k:+d}mm' if k else 'primary'
        assert scores.loc[name,col]==count
    f=pd.DataFrame(sample)
    print(f.to_string(index=False));print('Sample subtotal',f[['lst','gmt','partial','wrong','false_low','model']].sum().to_dict())
    return pd.concat(pack,ignore_index=True)

def model_check(m):
    lock=json.loads((R/'model_lock.json').read_text())
    for name,digest in lock['script_hash'].items():
        assert sha256((ROOT/'code'/name).read_bytes()).hexdigest()==digest
    dev=pd.read_csv(R/'development_scores.csv').query("subset=='primary'").sort_values(['MAE','RMSE','method'])
    assert dev.method.tolist()==lock['development_rank'] and dev.method.iloc[0]==lock['selected']=='boost'
    train=m[(m.year<=2021)&~m.group].copy()
    test=m[(m.year>=2022)&m.group].copy()
    assert len(train)==lock['fit_rows']==192030 and set(train.station).isdisjoint(test.station)
    assert train.station.nunique()==93 and test.station.nunique()==40
    print('Source hashes, ranking, split and training rows match',lock['time_utc'])
    # Independent training-site shift loss, with one count per eligible station-year.
    keys=['station','year']
    n=train.groupby(keys).year.transform('size')
    fit=train[n>=.9*(365+(train.year%4==0).astype(int))].copy()
    ids=fit.groupby(keys).ngroup().to_numpy()
    obs=np.bincount(ids[fit.truth>=fit.threshold],minlength=ids.max()+1)
    scores=[]
    for k in range(-20,81):
        z=np.bincount(ids[fit.hourly>=fit.threshold-k],minlength=ids.max()+1)
        scores.append((np.abs(z-obs).sum(),abs(k),k))
    shift=int(min(scores)[2])
    assert shift==14==json.loads((R/'test_parameters.json').read_text())['shift_mm']
    def X(frame):
        h=frame.hourly
        d=frame.threshold-h
        r=frame.threshold-frame.spline
        scale=frame.hf.clip(lower=1)+5
        pattern=frame.time_h.map({0:2,23:3}).fillna(0).where(frame.linear-h<=.01,1)
        return np.stack([d,r,frame.spline-h,frame.linear-h,frame.next0-h,frame.at23-h,frame.hf,
              frame.hf3,frame.hf_max,frame.slope,frame.curvature,frame.span,r/scale,d/scale,
              np.log1p(d.clip(lower=0)),pattern],axis=1)
    def near(z):return (z.threshold-z.hourly).between(1,250)
    tr=train.loc[near(train)]
    model=HistGradientBoostingClassifier(learning_rate=0.075,max_iter=80,max_leaf_nodes=7,
                           min_samples_leaf=40,l2_regularization=2,early_stopping=False,random_state=1907)
    model.fit(X(tr),(tr.truth>=tr.threshold).astype(int))
    estimates=pd.DataFrame({'station':test.station,'year':test.year,'actual':test.truth.ge(test.threshold),
                        'global_shift':test.hourly.ge(test.threshold-shift)})
    for col in ['hourly','linear','spline']:estimates[col]=test[col]>=test.threshold
    estimates['boost']=estimates.hourly.astype(float)
    estimates.loc[near(test),'boost']=model.predict_proba(X(test.loc[near(test)]))[:,1]
    estimates['boost_squared']=(estimates.boost-estimates.actual)**2
    estimates['boost_fn']=(estimates.boost<.5)&estimates.actual
    estimates['boost_fp']=(estimates.boost>=.5)&~estimates.actual
    estimates['days']=1
    t=estimates.groupby(keys).sum()
    t['eligible']=t.days>=.9*(365+(t.index.get_level_values('year')%4==0).astype(int))
    target=pd.read_csv(R/'test_station_year.csv',dtype={'station':str}).query('holdout').set_index(keys)
    assert t.index.equals(target.index)
    for k in t.columns:assert np.allclose(t[k],target[k],atol=1e-8,rtol=0),k
    print('Single locked model refit and four direct baselines match',len(t),'nonempty held-out station years')
    primary=t.query('eligible')
    print('Primary',len(primary),'station years, events',primary.actual.sum(),'boost MAE',
          (primary.boost-primary.actual).abs().mean(),'FN',primary.boost_fn.sum(),'FP',primary.boost_fp.sum())
    rare=test[(test.truth>=test.threshold)&(test.hourly<test.threshold-250)].set_index(keys)
    print('Beyond 250mm hard cutoff',rare[rare.index.isin(primary.index)][['date','hourly','truth','threshold']].to_string())
    return target.loc[primary.index].reset_index()

def sensitivity(t):
    b=pd.read_csv(R/'blocked_sensitivity.csv').set_index(['reference','blocking'])
    scores=pd.read_csv(R/'test_scores.csv').query("fold=='heldout' and subset=='primary'").set_index('method')
    t['region']=t.state.replace({'PA':'DE-PA','DE':'DE-PA','OR':'OR-WA','WA':'OR-WA'})
    for method,item in scores.iterrows():
        z=t[method]-t.actual
        assert abs(z.abs().mean()-item.MAE)<1e-8
        assert abs(z.mean()-item.bias)<1e-8 and abs((z**2).mean()**.5-item.RMSE)<1e-8
        assert abs(t[method+'_squared'].sum()/t.days.sum()-item.Brier)<1e-8
        assert item.FN==t[method+'_fn'].sum() and item.FP==t[method+'_fp'].sum()
    for group in ['region','state']:
        k=t[group].nunique()
        random=np.random.default_rng(6418)
        w=random.multinomial(k,[1/k]*k,size=10000)[:,pd.Categorical(t[group]).codes]
        w*=random.multinomial(4,[.25]*4,size=10000)[:,t.year-2022]
        for name in ['hourly','spline','global_shift','stratified']:
            diff=(t[name]-t.actual).abs()-(t.boost-t.actual).abs()
            den=w.sum(axis=1)
            delta=(w[den>0]@diff.to_numpy())/den[den>0]
            expected=b.loc[(name,group)]
            assert np.allclose(np.percentile(delta,[2.5,97.5]),[expected.p025,expected.p975],atol=1e-8,rtol=0)
            for category in [group,'year']:
                omit=pd.read_csv(R/'omit_one.csv',dtype={'omitted':str})
                omit=omit[(omit.reference==name)&(omit.block==category)]
                for row in omit.itertuples():
                    assert abs(diff[t[category].astype(str)!=row.omitted].mean()-row.MAE_reduction)<1e-8
    print('All ten primary method scores, four paired comparisons x two block schemes and omissions verified')
    print('Held-out MAE by equal-station, equal-jurisdiction, equal-broad-group weighting')
    for name in ['hourly','spline','global_shift','stratified','boost']:
        z=(t[name]-t.actual).abs()
        print(name,*[round(z.groupby(t[group]).mean().mean(),6) for group in ['station','state','region']])
def summary_check():
    x=pd.read_csv(R/'hourly_coverage.csv').query('full')
    y=pd.read_csv(R/'hourly_year_summary.csv').set_index(['calendar','year','edge'])
    keys=['calendar','year','edge']
    for field in ['n_days','full','clean','wrong_value','any_partial','true_event','false_low','false_high']:
        if field=='full':chk=x.groupby(keys).n_days.sum()
        elif field=='clean':chk=x[x.clean].groupby(keys).n_days.sum()
        else:chk=x.groupby(keys)[field].sum()
        assert chk.equals(y[field]),field
    print('Weighted annual totals and clean subset')
    print(x.groupby(['calendar','clean'])[['n_days','any_partial','wrong_value','false_low','true_event']].sum().to_string())
    z=pd.read_csv(R/'hourly_exceptions.csv').query("anomaly and calendar=='LST'")
    assert z.edge.all() and len(z)==1702
    print('Partial extrema both early, both late, only low late',
          (z.max_early & z.min_early).sum(),(z.max_late & z.min_late).sum(),((z.max_pc==100)&z.min_late).sum())
    q=download('recent/8735391_reversal.csv',product='water_level',station='8735391',time_zone='gmt',datum='STND',units='metric')
    csv6=list(csv.reader(io.StringIO(q.decode()),skipinitialspace=True))[1:]
    hr=download('hourly/8735391_2020.csv')
    csv1=list(csv.reader(io.StringIO(hr.decode()),skipinitialspace=True))[1:]
    for stamp in ('2020-07-09 18:00','2020-07-10 16:00'):
        prev=(datetime.fromisoformat(stamp)-timedelta(hours=6)).isoformat(sep=' ',timespec='minutes')
        point,=[row for row in csv6 if row[0]==stamp]
        hour,=[row for row in csv1 if row[0]==prev]
        assert point[-1].strip()=='v' and point[3]=='1' and hour[3]=='0' and mm(point[1])<mm(hour[1])
        print('8735391, GMT',stamp,'simultaneous hourly/6min heights mm',mm(hour[1]),mm(point[1]),'I',hour[3],point[3])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O so assertions are enabled')
    print('Python, numpy, pandas, scipy, sklearn',sys.version.split()[0],np.__version__,pd.__version__,scipy.__version__,sklearn.__version__)
    with threadpool_limits(1):
        summary_check()
        sensitivity(model_check(benchmark(stations())))
    print('Checks passed. Unique original response hashes verified:',len(META))

