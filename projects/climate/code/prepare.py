"""Stream one station at a time: daily QA and strictly hourly-based inputs."""
from records import *
from scipy.interpolate import CubicSpline
import argparse, time, warnings
def audit_hourly(day_raw,hourly_daily):
    dates=hourly_daily.index
    grid=day_matrix(day_raw.mm,dates,60)
    good=(day_raw.I==0)&(day_raw.L==0)
    known=day_matrix(good.astype(float),dates,60)==1
    n,ma,mi=extrema(grid)
    a=hourly_daily.copy()
    a['n']=n
    a['clean']=known.all(axis=1)&(n==24)
    a['raw_high']=ma
    a['raw_low']=mi
    for col in ('max','min'):
        stamp=a[col+'_t'].fillna(0).to_numpy(dtype=int)
        if np.any(stamp%60) or np.any(stamp<0) or np.any(stamp>=1440):
            raise ValueError("invalid hourly peak time")
        a[col+'_attained']=grid[np.arange(len(stamp)),stamp//60]==a[col].to_numpy()
    return a,grid
def fragments(a,grid,offset):
    cut=offset%24
    for frag,part in [('early',grid[:,:cut]),('late',grid[:,cut:])]:
        n,ma,mi=extrema(part)
        a[frag+'_pc']=n*100//24
        a[frag+'_high']=ma
        a[frag+'_low']=mi
    return a
def spline_and_features(hourly_gmt):
    """No smoothing across years or missing / flagged hours. Retrospective."""
    rows=[]
    for y in range(2016,2026):
        dates=pd.date_range(f'{y}-01-01',f'{y}-12-31',name='date')
        data=hourly_gmt.reindex(pd.date_range(dates[0],dates[-1]+pd.Timedelta(hours=23),freq='h'))
        raw=data.mm.where((data.I==0)&(data.L==0)).to_numpy(dtype=float)
        grid=raw.reshape(-1,24)
        mask=np.isfinite(raw)
        lo=np.flatnonzero(mask & ~np.r_[False,mask[:-1]])
        hi=np.flatnonzero(mask & ~np.r_[mask[1:],False])+1
        byhour=np.full(len(raw),np.nan)
        for i,j in zip(lo,hi):
            if j-i<25: continue
            length=j-i
            fit=CubicSpline(np.arange(length),raw[i:j])
            interp=fit(np.arange((length-1)*10)/10.).reshape(-1,10)
            byhour[i:j-1]=interp.max(axis=1)
        baseline=byhour.reshape(-1,24).max(axis=1)
        dailymax=grid.max(axis=1)
        dailymin=grid.min(axis=1)
        midnight=np.r_[grid[1:,0],np.nan]
        final_step=grid[:,-1]+0.9*(midnight-grid[:,-1])
        linear=np.maximum(dailymax,final_step)
        timing=np.argmax(grid,axis=1)
        amplitude=dailymax-dailymin
        roughness=np.median(np.abs(np.diff(grid,4,axis=1)),axis=1)/np.sqrt(70)
        high_var=np.max(np.abs(np.diff(grid,3,axis=1)),axis=1)/np.sqrt(20)
        hourly_slope=np.max(np.abs(np.diff(grid,1,axis=1)),axis=1)
        rough3=np.median(np.abs(np.diff(grid,3,axis=1)),axis=1)/np.sqrt(20)
        curvature=np.median(np.abs(np.diff(grid,2,axis=1)),axis=1)
        dd=pd.DataFrame(dict(hourly=dailymax,spline=baseline,linear=linear,
            next0=midnight,at23=grid[:,-1],time_h=timing,span=amplitude,
            hf=roughness,hf3=rough3,hf_max=high_var,slope=hourly_slope,curvature=curvature),index=dates)
        rows.append(dd)
    return pd.concat(rows)
def prepare_one(sid,station):
    offset=int(station.offset)
    point=hourly(sid)
    utc_points=point.copy(deep=False)
    utc_points.index=point.index-pd.Timedelta(hours=offset)
    # No local data dependence in the UTC benchmark except the point clock conversion.
    hourly_utc=parse_daily(sid,'h','utc')
    six_utc=parse_daily(sid,'6','utc')
    hourly_lst=parse_daily(sid,'h','daily')
    six_lst=parse_daily(sid,'6','daily')
    au,_=audit_hourly(utc_points,hourly_utc)
    al,grid=audit_hourly(point,hourly_lst)
    al=fragments(al,grid,offset)
    f=spline_and_features(utc_points)
    f['truth']=six_utc['max']
    f['threshold']=int(station.nos_minor)
    f['six_time']=six_utc['max_t']
    f['day_h']=hourly_utc['max']
    f['day_min']=hourly_utc['min']
    f['clean_h']=au.clean
    f['pair']=complete(hourly_utc)&complete(six_utc)
    f['model_ok']=f.pair & au.clean & np.isfinite(f.spline) & (f.day_h==f.hourly)
    f['next_all']=pd.Series(au.index+pd.Timedelta(days=1),index=au.index).map(utc_points.mm)
    d=WORK/'by_station'
    d.mkdir(exist_ok=True,parents=True)
    # Gzip CSV is portable across analysis environments.
    for tag,x in [('h_gmt',au),('h_lst',al),('six_gmt',six_utc),('six_lst',six_lst),('model',f)]:
        x.to_csv(d/f'{sid}_{tag}.csv.gz',index=True,compression={'method':'gzip','compresslevel':2,'mtime':0},float_format='%.8f')
def ready(sid):
    return all((RAW/f'hourly/{sid}_{y}.csv.gz').exists() for y in range(2016,2026)) and all((RAW/f'{z}/{sid}_{k}.json.gz').exists() for z in ('daily','utc') for k in ('h','6'))
def main():
    pp=argparse.ArgumentParser()
    pp.add_argument('--ready',action='store_true')
    pp.add_argument('--force',action='store_true')
    pp.add_argument('--stations',nargs='+')
    args=pp.parse_args()
    status=[]
    s=stations()
    s.reset_index().to_csv(OUT/'stations.csv',index=False)
    for sid,row in s.iterrows():
        if args.stations and sid not in args.stations:continue
        if args.ready and not ready(sid):continue
        if not args.force and (WORK/'by_station'/f'{sid}_model.csv.gz').exists():continue
        t=time.monotonic()
        try:
            prepare_one(sid,row)
            print(sid,'ok',round(time.monotonic()-t,1),flush=True)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,AssertionError) as err:
            print(sid,'failed',repr(err),flush=True)
            status.append((sid,repr(err)))
    if status:raise RuntimeError(status)
if __name__=='__main__':main()
