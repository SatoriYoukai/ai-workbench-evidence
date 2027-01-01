"""Reconstruct daily six-minute threshold exceedance counts from hourly observations.

Prespecified development: fit 2016-19, choose once on 2020-21, never use a
withheld jurisdiction or 2022+ label for fitting, model selection or calibration.
"""
from records import *
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
import argparse,json,hashlib,datetime as dt
from threadpoolctl import threadpool_limits
Y0=2016
TUNE=2020
TEST=2022
FEATURES=['hourly','spline','linear','next0','at23','time_h','span','hf','hf3','hf_max','slope','curvature','threshold']
def years(group='develop'):
    sets=[]
    for sid,s in stations().iterrows():
        if group in ('develop','fit') and s.holdout:continue
        p=WORK/'by_station'/f'{sid}_model.csv.gz'
        a=pd.read_csv(p)
        a['year']=a.date.str[:4].astype(int)
        if group=='test':a=a.loc[a.year>=TEST].copy()
        elif group in ('fit','develop'):a=a.loc[a.year<TEST].copy()
        else:raise ValueError('invalid split')
        a=a.loc[a.model_ok].copy()
        a['station']=sid;a['state']=s.state;a['holdout']=bool(s.holdout)
        sets.append(a[['station','state','holdout','date','year']+FEATURES+['truth']])
    u=pd.concat(sets,ignore_index=True)
    u['days']=u.groupby(['station','year']).year.transform('size')
    u['eligible']=u.days>=np.where(u.year%4==0,366,365)*.90
    return u
def cdf(table,dist):
    vals=np.sort(table)
    return 1-np.searchsorted(vals,dist,side='left')/len(vals)
def event_shape(x):
    # Purely observable daily features. The right endpoint of a day is not a sample.
    return np.select([x.linear>x.hourly+0.01,x.time_h.eq(0),x.time_h.eq(23)],[1,2,3],default=0)
def cells(x,rich):
    rough=np.searchsorted([6.,12.,24.,48.],x.hf)
    gain=np.searchsorted([1.,5.,15.,35.,65.],x.spline-x.hourly)
    amp=np.searchsorted([600.,1500.,3000.],x.span)
    return rough+5*gain+30*event_shape(x)+(120*amp if rich else 0)
def empirical(train,x,method):
    if method=='gap':
        return cdf((train.truth-train.hourly).to_numpy(),(x.threshold-x.hourly).to_numpy())
    resid=(train.truth-train.spline).to_numpy()
    shift=(x.threshold-x.spline).to_numpy()
    out=cdf(resid,shift)
    if method=='spline_cdf':return out
    for rich in ([False,True] if method=='stratified' else [False]):
        cells_tr=cells(train,rich);cells_x=cells(x,rich)
        # Shrink small empirical cells to the less detailed survival function.
        for k in np.unique(cells_x):
            a=resid[cells_tr==k]
            if not len(a):continue
            target=cells_x==k
            weight=len(a)/(len(a)+120)
            out[target]=weight*cdf(a,shift[target])+(1-weight)*out[target]
    return np.where(x.hourly>=x.threshold,1.,out)
def matrix(x):
    margin=x.threshold-x.hourly
    r=np.maximum(x.hf,1)
    return np.column_stack([margin,x.threshold-x.spline,x.spline-x.hourly,
        x.linear-x.hourly,x.next0-x.hourly,x.at23-x.hourly,x.hf,x.hf3,x.hf_max,
        x.slope,x.curvature,x.span,(x.threshold-x.spline)/(r+5),margin/(r+5),
        np.log1p(np.maximum(margin,0)),event_shape(x)])
def trained(train,x,kind):
    # Known hourly positives and remote negatives get shared deterministic decisions.
    def near(t):return (t.hourly<t.threshold)&(t.hourly>=t.threshold-250)
    p=np.asarray(x.hourly>=x.threshold,dtype=float)
    z=train[near(train)]
    if kind=='logit':
        model=make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=500,random_state=1907))
    else:
        model=HistGradientBoostingClassifier(max_leaf_nodes=7,max_iter=80,learning_rate=.075,
                min_samples_leaf=40,l2_regularization=2,random_state=1907,early_stopping=False)
    model.fit(matrix(z),z.truth>=z.threshold)
    idx=near(x)
    if idx.any():p[idx]=model.predict_proba(matrix(x[idx]))[:,1]
    return p
def shift_fit(train):
    u=train.loc[train.eligible].copy()
    groups=pd.factorize(u.station+'_'+u.year.astype(str))[0]
    actual=np.bincount(groups,weights=(u.truth>=u.threshold).astype(float))
    best=None
    for k in range(-20,81):
        estimate=np.bincount(groups,weights=(u.hourly+k>=u.threshold).astype(float))
        loss=np.abs(estimate-actual).mean()
        key=(loss,abs(k),k)
        if best is None or key<best:best=key
    return best[-1]
def predict(train,test):
    x=test[FEATURES]
    if train.year.max()>=test.year.min():raise ValueError("time leakage")
    if train.holdout.any() or train.state.isin(HOLDOUT).any():raise ValueError("site leakage")
    if set(test.loc[test.holdout,'station']) & set(train.station):raise ValueError("site overlap")
    shift=shift_fit(train)
    out={}
    for name in ('hourly','linear','spline'):
        out[name]=np.asarray(x[name]>=x.threshold,dtype=float)
    out['global_shift']=np.asarray(x.hourly+shift>=x.threshold,dtype=float)
    for name in ('gap','spline_cdf','rough_gain','stratified'):
        out[name]=empirical(train,x,name)
    for name in ('logit','boost'):
        out[name]=trained(train,x,name)
    if not all(np.all((a>=-1e-9)&(a<=1.00000001)) for a in out.values()):raise ValueError('invalid score')
    return out,shift
def evaluate(train,test,tag):
    out,shift=predict(train,test)
    keys=['station','state','year','holdout','days','eligible']
    ix=test[keys].copy()
    ix['actual']=(test.truth>=test.threshold).astype(int)
    for name,p in out.items():
        ix[name]=p
        ix[name+'_squared']=(p-ix.actual)**2
        ix[name+'_fn']=((p<.5)&(ix.actual==1)).astype(int)
        ix[name+'_fp']=((p>=.5)&(ix.actual==0)).astype(int)
    groups=ix.groupby(keys,as_index=False).sum()
    groups.to_csv(OUT/f'{tag}_station_year.csv',index=False,float_format='%.9f')
    rows=[]
    for fold in ('heldout','returning'):
        g=groups[groups.holdout==(fold=='heldout')]
        if not len(g): continue
        if tag=='development':fold='development'
        subsets={'primary':g[g.eligible],'all_years':g}
        if tag=='test':
            omit=['8638610','8575512','8518750','8665530','9414290']
            exposed=g.station.isin(omit) | ((g.station=='8771341')&(g.year==2025))
            subsets['exclude_QA']=g[g.eligible & ~exposed]
            subsets['exclude_islands']=g[g.eligible & ~g.station.str.startswith('1')]
        for subset,z in subsets.items():
            for name in out:
                diff=z[name]-z.actual
                rows.append(dict(fold=fold,subset=subset,method=name,stations=z.station.nunique(),n=len(z),
                                 days=z.days.sum(),observed=int(z.actual.sum()),estimated=z[name].sum(),
                                 MAE=diff.abs().mean(),rounded_MAE=(np.floor(z[name]+.5)-z.actual).abs().mean(),
                                 RMSE=np.sqrt((diff**2).mean()),bias=diff.mean(),Brier=z[name+'_squared'].sum()/z.days.sum(),
                                 FN=int(z[name+'_fn'].sum()),FP=int(z[name+'_fp'].sum())))
    stats=pd.DataFrame(rows)
    stats.to_csv(OUT/f'{tag}_scores.csv',index=False,float_format='%.10f')
    return stats,shift
def script_hash():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__),Path(__file__).with_name('prepare.py'),Path(__file__).with_name('records.py'))}
def run(mode):
    dev=years('develop')
    info=OUT/'model_lock.json'
    if mode=='develop':
        stats,shift=evaluate(dev[dev.year<TUNE],dev[dev.year>=TUNE],'development')
        primary=stats[stats.subset.eq('primary')].sort_values(['MAE','RMSE','method'])
        chosen=primary.iloc[0].method
        print(primary.to_string(index=False))
        record=dict(time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),development_rank=primary.method.tolist(),
                    selected=chosen,shift_fit_only=int(shift),script_hash=script_hash(),fit_rows=len(dev),
                    fit_stations=dev.station.nunique(),sites_excluded=sorted(HOLDOUT))
        if info.exists():
            old=json.loads(info.read_text(encoding='utf8'))
            if any(old[k]!=v for k,v in record.items() if k!='time_utc'):
                raise ValueError("Locked model differs. Do not revise after evaluation.")
        else:info.write_text(json.dumps(record,indent=2),encoding='utf8')
    elif mode=='test':
        old=json.loads(info.read_text(encoding='utf8'))
        if old['script_hash']!=script_hash():raise RuntimeError('Model scripts changed after freeze')
        test=years('test')
        stats,shift=evaluate(dev,test,'test')
        (OUT/'test_parameters.json').write_text(json.dumps(dict(selected=old['selected'],shift_mm=int(shift)),indent=2),encoding='utf8')
        print(stats[stats.subset.eq('primary')].to_string(index=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('develop','test'));args=p.parse_args()
    with threadpool_limits(1):run(args.mode)
