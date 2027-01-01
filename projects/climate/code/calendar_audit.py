"""Match all available hourly extrema and times to every underlying verified hour."""
from records import *
import argparse,calendar,json
def read(sid,tag):
    return pd.read_csv(WORK/'by_station'/f'{sid}_{tag}.csv.gz',index_col=0,parse_dates=True)
def marks(a,sid,s,tz):
    offset=int(s.offset);cut=(offset%24)*60
    index=a.index
    b=index.is_month_end if offset<0 else index.is_month_start
    a['calendar']=tz
    a['station']=sid;a['offset']=offset;a['threshold']=s.nos_minor
    a['year']=index.year
    a['edge']=b
    a['full']=a.n==24
    a['reported_pair']=a['max'].notna()&a['min'].notna()
    a['asym_pc']=a.max_pc.ne(a.min_pc) & a.reported_pair
    a['wrong_max']=a['max'].ne(a.raw_high)&a['max'].notna()
    a['wrong_min']=a['min'].ne(a.raw_low)&a['min'].notna()
    a['wrong_time']=~(a['max_attained']&a['min_attained']) & a.reported_pair
    a['wrong_value']=a.wrong_max|a.wrong_min
    a['false_low']=(a.raw_high>=s.nos_minor)&(a['max']<s.nos_minor)
    a['false_high']=(a.raw_high<s.nos_minor)&(a['max']>=s.nos_minor)
    a['true_event']=(a.raw_high>=s.nos_minor)
    a['screened_event']=a.true_event&(a.max_pc<100)
    a['max_partial']=a.max_pc.lt(100)
    a['min_partial']=a.min_pc.lt(100)
    a['complete_wrong']=((a.max_pc==100)&a.wrong_max)|((a.min_pc==100)&a.wrong_min)
    a['any_partial']=a.max_partial|a.min_partial
    a['anomaly']=~a.reported_pair|a.any_partial|a.wrong_value|a.wrong_time
    if tz=='LST':
        for name,raw in [('max','high'),('min','low')]:
            for frag in ('early','late'):
                match=(a[name+'_t']<cut) if frag=='early' else (a[name+'_t']>=cut)
                a[f'{name}_{frag}']=match & a[name+'_attained'] & (a[frag+'_pc']==a[name+'_pc']) & (a[frag+'_'+raw]==a[name])
    return a
def main():
    pp=argparse.ArgumentParser()
    pp.add_argument('--ready',action='store_true')
    args=pp.parse_args()
    prefix='pilot_' if args.ready else ''
    result=[];excerpt=[];sites=[]
    z=stations()
    sums=['reported_pair','clean','asym_pc','max_partial','min_partial','wrong_max','wrong_min','wrong_time','wrong_value','false_low','false_high','true_event','screened_event','complete_wrong','any_partial','anomaly']
    for sid,s in z.iterrows():
        if args.ready and not (WORK/'by_station'/f'{sid}_model.csv.gz').exists():continue
        print(sid,flush=True)
        for tz in ('GMT','LST'):
            a=marks(read(sid,'h_'+tz.lower()),sid,s,tz)
            group=a[['calendar','station','offset','year','edge','full','clean']].copy()
            group['n_days']=1
            group['n_points']=a.n
            group['n_reported_max']=a['max'].notna()
            group['n_reported_min']=a['min'].notna()
            for name in sums:
                if name!='clean':group[name]=a[name] & a.full
            g=group.groupby(['calendar','station','offset','year','edge','full','clean'],as_index=False).sum()
            result.append(g)
            keep=a.full & (a.anomaly|((tz=='LST')&a.edge&(a.index>=pd.Timestamp('2024-12-01'))))
            e=a[keep].copy().reset_index()
            if len(e):excerpt.append(e)
            st={'station':sid,'offset':s.offset,'calendar':tz,'dates':len(a),'full':int(a.full.sum())}
            for name in sums:st[name]=int((a.full & a[name]).sum())
            sites.append(st)
    tab=pd.concat(result,ignore_index=True)
    tab.to_csv(OUT/f'{prefix}hourly_coverage.csv',index=False)
    cases=pd.concat(excerpt,ignore_index=True)
    cases.to_csv(OUT/f'{prefix}hourly_exceptions.csv',index=False,float_format='%.0f')
    pd.DataFrame(sites).to_csv(OUT/f'{prefix}hourly_by_station.csv',index=False)
    tmp=tab[tab.full].copy()
    # Boolean group labels have to be weighted by the size of the group.
    tmp['full']=tmp['n_days']
    tmp['clean']=tmp['n_days']*tmp['clean'].astype(int)
    summary=tmp.groupby(['calendar','year','edge']).sum(numeric_only=True).drop(columns=['offset'],errors='ignore')
    if not (summary.full==summary.n_days).all() or (summary.clean>summary.n_days).any():
        raise ValueError('inconsistent count columns')
    summary.to_csv(OUT/f'{prefix}hourly_year_summary.csv')
    print(summary[['n_days','max_partial','min_partial','wrong_max','wrong_min','false_low','false_high','any_partial','complete_wrong']].to_string())
if __name__=='__main__':main()
