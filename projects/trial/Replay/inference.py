"""Protocol-level contrasts. All bootstrap draws use whole seed vectors."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from outcomes import *

def signs(x):
    plus=int(np.count_nonzero(x>0))
    minus=int(np.count_nonzero(x<0))
    n=plus+minus
    p=2*sum(math.comb(n,k) for k in range(min(plus,minus)+1))/(1<<n)
    return dict(n_positive=plus,n_negative=minus,n_equal=len(x)-n,p_two_sided=min(1.,p))
def holm(p):
    out=[0.]*len(p);maximum=0.
    for j,i in enumerate(sorted(range(len(p)),key=lambda i:p[i])):
        maximum=max(maximum,(len(p)-j)*p[i])
        out[i]=min(1.,maximum)
    return out
def weights(n):
    # Frequencies of independent with-replacement resamples of whole seed vectors.
    rng=np.random.default_rng(20270101+n)
    return rng.multinomial(n,np.full(n,1/n),size=20000).astype(np.float64)/n
def interval(x,w):
    samples=w@x
    lo,hi=np.quantile(samples,[.025,.975])
    return dict(mean=float(x.mean()),median=float(np.median(x)),lo=float(lo),hi=float(hi),
                minimum=float(x.min()),maximum=float(x.max()),**signs(x))
def summary(rows,seeds,stage):
    summaries=[];changes=[]
    w=weights(len(seeds))
    for t in (10,50,100,200):
        for ds in DATA:
            bundle={}
            for mode in MODES:
                batch=[r for r in rows if r['step']==t and r['dataset']==ds and r['mode']==mode]
                assert [r['seed'] for r in batch]==seeds
                fields=['history','published','clean','gap','selection_component','proposal_component','changed','same_changed','tie_changed','test_first_tie','archive_gap','clean_val_gain']
                d={f:np.array([r[f] for r in batch],dtype='f8') for f in fields};bundle[mode]=d
                rec=dict(stage=stage,dataset=ds,step=t,mode=mode,n=len(seeds),**interval(d['gap'],w))
                rec.update({f:float(v.mean()) for f,v in d.items() if f!='gap'})
                rec['history_clean_gap']=rec.pop('archive_gap')
                rec['first_tie_sensitivity']=float((d['test_first_tie']-d['clean']).mean())
                summaries.append(rec)

            ref=bundle['only_adj']
            for mode in ('only_zc','zc_and_adj'):
                b=bundle[mode]
                old=b['published']-ref['published'];new=b['clean']-ref['clean'];effect=new-old
                units=NS[ds]/100
                count_delta=(np.rint(b['clean']*units)-np.rint(ref['clean']*units))-(np.rint(b['published']*units)-np.rint(ref['published']*units))
                ic=interval(new,w)
                rec=dict(stage=stage,dataset=ds,step=t,mode=mode,n=len(seeds),
                    old_mean=float(old.mean()),clean_mean=float(new.mean()),history_mean=float((b['history']-ref['history']).mean()),
                    clean_ci_low=ic['lo'],clean_ci_high=ic['hi'],
                    clean_positive=int((new>0).sum()),clean_negative=int((new<0).sum()),
                    signed_count_p=signs(count_delta)['p_two_sided'],**interval(effect,w),holm_p=None)
                changes.append(rec)
    family=[c for c in changes if c['mode']=='zc_and_adj' and c['step']==200]
    for r,p in zip(family,holm([r['p_two_sided'] for r in family])):
        r['holm_p']=p
    return summaries,changes
def table(stages,name):
    dest=ROOT/'results'/name;dest.mkdir(parents=True,exist_ok=True)
    rows=[];stats=[];seeds=[]
    for stage in stages:
        a,b=stage_data(stage)
        rows.extend(a);stats.extend(b);seeds.extend(FROZEN[stage])
    summaries,changes=summary(rows,seeds,name)
    save_table(dest/'reproduction.csv',stats)
    save_table(dest/'per_seed.csv',rows)
    save_table(dest/'absolute.csv',summaries)
    save_table(dest/'relative.csv',changes)
    print(name,'datasets x methods x seeds',len(stats),
          'fully matching',sum(not s['mismatch'] for s in stats),
          'matching at final',sum(s['replayed_last']==s['reported_last'] for s in stats),
          'max error pp',max(s['maximum_error_pp'] for s in stats))
    for s in summaries:
        if s['step']==200:print(s['dataset'],s['mode'],[round(s[k],5) for k in ('published','clean','mean','lo','hi','selection_component','proposal_component')])
    for c in changes:
        if c['step']==200 and c['mode']=='zc_and_adj':
            print('interaction',c['dataset'],[round(c[k],5) for k in ('old_mean','clean_mean','mean','lo','hi','holm_p')])
if __name__=='__main__':
    assert signs(np.array([1.,1.,1.]))['p_two_sided']==.25
    assert signs(np.zeros(20))['p_two_sided']==1
    assert abs(holm([.001,.02,.5])[1]-.04)<1e-12
    for a in sys.argv[1:]:
        stages=['gate','holdout'] if a=='both' else ['gate','holdout','extension','calibration'] if a=='all' else [a]
        table(stages,a)
