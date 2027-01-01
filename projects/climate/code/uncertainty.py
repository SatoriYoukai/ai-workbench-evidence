"""Paired sensitivity to geographic blocks and calendar years, not confidence for coastlines."""
import json
from records import *
def paired_delta(x,ref,method):
    return (x[ref]-x.actual).abs()-(x[method]-x.actual).abs()
def crossed(block,year,num,den,seed=6418,B=10000):
    b,levels=pd.factorize(block,sort=True)
    t,ys=pd.factorize(year,sort=True)
    rng=np.random.default_rng(seed)
    def weights(k):return rng.multinomial(k,[1./k]*k,size=B)
    w=weights(len(levels));v=weights(len(ys))
    def aggregate(values):
        tab=np.zeros((len(levels),len(ys)))
        np.add.at(tab,(b,t),np.asarray(values,dtype=float))
        return ((w@tab)*v).sum(axis=1)
    f=aggregate(num);g=aggregate(den)
    beta=f[g>0]/g[g>0]
    return dict(blocks=len(levels),years=len(ys),draws=len(beta),p025=np.quantile(beta,.025),p975=np.quantile(beta,.975))
def main():
    locked=json.loads((OUT/'model_lock.json').read_text())['selected']
    x=pd.read_csv(OUT/'test_station_year.csv',dtype={'station':str})
    x=x[x.eligible&x.holdout].copy()
    x['region']=x.state.replace({'PA':'DE-PA','DE':'DE-PA','OR':'OR-WA','WA':'OR-WA'})
    score=pd.read_csv(OUT/'test_scores.csv')
    methods=score.method.unique()
    out=[];diagnosis=[]
    for comp in methods:
        diff=paired_delta(x,comp,locked)
        for group in ['state','region']:
            b=crossed(x[group],x.year,diff,np.ones(len(x)))
            out.append(dict(method=locked,reference=comp,blocking=group,MAE_reduction=diff.mean(),**b))
        for group in ['state','region','year']:
            for k in sorted(x[group].unique()):
                omit=x[group]!=k
                diagnosis.append(dict(method=locked,reference=comp,block=group,omitted=k,n=omit.sum(),MAE_reduction=diff[omit].mean()))
    pd.DataFrame(out).to_csv(OUT/'blocked_sensitivity.csv',index=False,float_format='%.9f')
    pd.DataFrame(diagnosis).to_csv(OUT/'omit_one.csv',index=False,float_format='%.9f')
    diagnostics=[]
    for key in ['state','region','year','station']:
        for k,y in x.groupby(key):
            for method in methods:
                d=y[method]-y.actual
                diagnostics.append(dict(block=key,value=k,method=method,n=len(y),total=int(y.actual.sum()),est=y[method].sum(),MAE=d.abs().mean(),RMSE=np.sqrt((d**2).mean()),bias=d.mean()))
    pd.DataFrame(diagnostics).to_csv(OUT/'test_heterogeneity.csv',index=False,float_format='%.9f')
if __name__=='__main__':main()
