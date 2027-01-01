"""Exploratory after scoring. Reuse the draft after transfer timeout. Keep the original endpoint unchanged."""
from pathlib import Path
from itertools import product
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import check_inputs,receipt_check,HERE,get,rows,R,source,eq

def compare(path):
    qs,ans,pk=check_inputs()
    decision=get(R/'decision.json')
    strict,regular,cost=receipt_check(qs,ans,decision)
    v,t=source(path)
    assert len(set(sum(pk,[])))==40*54
    # One shared deterministic order of the codes. No codes recur across tasks.
    # If both sets contain a and b, distinct winners a and b would have to precede one another.
    # Otherwise one can place a winner exclusive to one set first, then the other winner.
    def bounds(s,u,test):
        dif=[test[b]-test[a] for a,b in product(s,u) if a==b or a not in u or b not in s]
        return min(dif),max(dif)
    result={}
    for policy in ('pilot_on_failure','draft_if_available'):
        items=[]
        for i,(g,a) in enumerate(ans.items()):
            for j,ds in enumerate(('cifar10','cifar100','ImageNet16-120')):
                task='ABC'[j]+g[1:]
                pool=pk[3*i+j]
                proposals={r:a.get(r,[[],[],[]])[j] for r in 'ST'}
                used=False
                if policy=='draft_if_available' and 'T' not in a and 'I' in a:
                    assert 'T' in qs[g]
                    proposals['T']=a['I'][j];used=True
                full={r:pool[:3]+picks for r,picks in proposals.items()}
                val={c:int(v[ds,c]['val_hits']) for c in pool}
                test={c:int(t[ds,c]['test_hits']) for c in pool}
                nt,={int(t[ds,c]['test_n']) for c in pool}
                scale=30000//nt
                top={r:[c for c in allcells if val[c]==max(map(val.get,allcells))] for r,allcells in full.items()}
                s,u=top['S'],top['T']
                delta=test[u[0]]-test[s[0]]
                lower,upper=bounds(s,u,test)
                items.append(dict(group=g,task=task,draft_fallback=used,S_top=s,T_top=u,
                    units=delta*scale,common_min_units=lower*scale,common_max_units=upper*scale))
        policy_result={}
        for name,ids in [('all',list(qs)),('complete',strict)]:
            z=[r for r in items if r['group'] in ids]
            unit={g:sum(r['units'] for r in z if r['group']==g) for g in ids}
            if policy=='pilot_on_failure':assert all(d==decision['groups'][g] for g,d in unit.items())
            policy_result[name]=dict(n=len(ids),units=unit,
              mean_pp=sum(unit.values())/(900*len(ids)),
              affected_tasks=[r for r in z if r['units'] or r['common_max_units'] or r['common_min_units'] or r['draft_fallback']],
              common_priority_pp=[sum(r[k] for r in z)/(900*len(ids)) for k in ['common_min_units','common_max_units']])
        result[policy]=policy_result
    return result

if __name__=='__main__':
    assert len(sys.argv)==2 and __debug__
    data=compare(Path(sys.argv[1]))
    if (R/'fallback.json').is_file():assert data==get(R/'fallback.json')
    print(json.dumps(data,indent=2))
