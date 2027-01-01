"""Resolution comparison with time/date-quality, threshold and midnight stress tests."""
from records import *
from calendar_audit import read
from uncertainty import crossed
def summarize(x):
    return dict(days=len(x),hour=int(x.hour.sum()),six=int(x.six.sum()),
                six_only=int(x.six_only.sum()),hour_only=int(x.hour_only.sum()),
                n_any=int((x.hour|x.six).sum()),n_neither=int((~x.hour&~x.six).sum()),
                hour_only_inferred_or_missing=int((x.hour_only&~x.clean_h).sum()),
                six_only_23=int((x.six_only&x.six_time.ge(1380)).sum()),
                six_only_2354=int((x.six_only&x.six_time.eq(1434)).sum()),
                six_only_next0=int((x.six_only&x.next0_hit).sum()),
                six_only_next0_unknown=int((x.six_only & x.next_all.isna()).sum()),
                robust_flip_20=int((x.six_only & x.hmargin.lt(-20) & x.smargin.ge(20)).sum()),
                any_reversal=int((x.truth<x.day_h).sum()),
                median_gap_mm=(x.truth-x.day_h).median() if len(x) else np.nan,
                p95_gap_mm=(x.truth-x.day_h).quantile(.95) if len(x) else np.nan)
def compare(a,th):
    x=a.copy()
    x['hour']=x.day_h>=th
    x['six']=x.truth>=th
    x['six_only']=x.six & ~x.hour;x['hour_only']=x.hour&~x.six
    x['hmargin']=x.day_h-th;x['smargin']=x.truth-th
    x['next0_hit']=x.next_all>=th
    return x
def main():
    yearly=[];cuts=[];cases=[];availability=[]
    for sid,s in stations().iterrows():
        a=read(sid,'model')
        hours=read(sid,'h_gmt')
        six=read(sid,'six_gmt')
        th=s.nos_minor
        paired=a[a.pair].copy()
        base=compare(paired,th)
        for y,g in a.groupby(a.index.year):
            gy=base.loc[base.index.year==y]
            yearly.append(dict(station=sid,state=s.state,year=y,hld=s.holdout,calendar_days=len(g),**summarize(gy)))
        availability.append(dict(station=sid,n=len(a),absent_hour=a.day_h.isna().sum(),absent_six=a.truth.isna().sum(),
                incomplete_hour=hours.max_pc.lt(100).sum(),incomplete_six=six.max_pc.lt(100).sum(),
                inferred_hour=hours.max_flag.eq(1).sum(),inferred_six=six.max_flag.eq(1).sum(),
                full_both=(hours.max_pc.eq(100)&six.max_pc.eq(100)).sum(),pairs=len(base),eligible_model=a.model_ok.sum()))
        e=base.loc[(base.six_only|base.hour_only)].copy()
        e['station']=sid;e['state']=s.state
        cases.append(e.reset_index())
        lst_h=read(sid,'h_lst')
        lst_s=read(sid,'six_lst')
        mask=complete(lst_h)&complete(lst_s)
        lst=pd.DataFrame(dict(day_h=lst_h['max'],truth=lst_s['max'],six_time=lst_s.max_t,clean_h=lst_h.clean,
                          next_all=np.nan),index=lst_h.index)[mask]
        lens={'primary':base,'all_hours_clean':base[base.clean_h & (base.hourly==base.day_h)],
              'drop_dec31':base[~((base.index.month==12)&(base.index.day==31))],
              'drop_midnight_positive_or_missing':base[base.next_all.notna()&~base.next0_hit],
              'LST_complete':compare(lst,th),
              'show_all_complete':compare(a[hours.max_pc.eq(100)&six.max_pc.eq(100)],th)}
        if not sid.startswith("1"):lens['exclude_pacific_islands']=base
        for k in (-50,-20,-10,1,10,20,50):
            lens[f'offset_{k:+d}mm']=compare(paired,th+k)
        if pd.notna(s.nws_minor):lens['NWS_minor']=compare(paired,s.nws_minor)
        if pd.notna(s.nos_moderate):lens['NOS_moderate']=compare(paired,s.nos_moderate)
        for scenario,u in lens.items():
            cuts.append(dict(station=sid,scenario=scenario,**summarize(u)))
    columns=['station','state','date','threshold','truth','day_h','six_time','hourly','clean_h','hour_only','six_only',
             'hmargin','smargin','next_all','next0_hit','spline','linear','model_ok']
    pd.concat(cases,ignore_index=True)[columns].to_csv(OUT/'threshold_disagreements.csv',index=False,float_format='%.3f')
    pd.DataFrame(availability).to_csv(OUT/'sampling_coverage.csv',index=False)
    site=pd.DataFrame(cuts)
    site.to_csv(OUT/'sampling_by_site.csv',index=False)
    sums=site.drop(columns=['median_gap_mm','p95_gap_mm']).groupby('scenario').sum(numeric_only=True)
    sums['unique_sites']=site.groupby('scenario').station.nunique()
    sums['sites_with_events']=site[site.six>0].groupby('scenario').station.nunique()
    sums['fraction_six_only']=sums.six_only/sums.six
    sums['equal_station_fraction']=(site.six_only/site.six.replace(0,np.nan)).groupby(site.scenario).mean()
    sums.to_csv(OUT/'sampling_sensitivity.csv',float_format='%.8f')
    annual=pd.DataFrame(yearly)
    annual.to_csv(OUT/'annual_counts.csv',index=False)
    results=[]
    for key in ('state','station'):
        b=crossed(annual[key],annual.year,annual.six_only,annual.six)
        results.append(dict(group=key,ratio=annual.six_only.sum()/annual.six.sum(),**b))
    pd.DataFrame(results).to_csv(OUT/'sampling_reweight.csv',index=False)
    print(sums[['days','hour','six','six_only','hour_only','fraction_six_only','equal_station_fraction']].to_string())
if __name__=='__main__':main()
