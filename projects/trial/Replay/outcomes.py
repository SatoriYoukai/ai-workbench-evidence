"""Check historical scores, score validation-only searches and reproduce archive ties."""
from pathlib import Path
import sys,os,time,json,csv,random,math,hashlib
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from plan import plan
from search import DATA,MODES,arr,random_batches,check,np
FROZEN=json.loads((ROOT/'frozen.json').read_bytes())
assert FROZEN==plan()
NS={'cifar10':10000,'cifar100':5000,'ImageNet16-120':3000}
def archive(scores,ids):
    pool=ids[:100].copy()
    for i in ids[100:]:
        val=scores[i]
        for j,k in enumerate(pool):
            if scores[k]<val:
                pool[j]=i
                break
    best=max(pool,key=lambda i:scores[i])
    assert scores[best]==max(scores[j] for j in ids)
    return best
@lru_cache(None)
def codes(ds):
    return (ROOT/'tables'/(ds+'.ids')).read_text(encoding='utf8').splitlines()
def inspect(row,seed):
    ids=row['ids']
    assert len(ids)==200 and all(isinstance(i,int) and 0<=i<15625 for i in ids)
    init,batches=random_batches(seed)
    assert ids[:10]==init
    from collections import Counter
    for j,batch in enumerate(batches,1):
        assert not(Counter(ids[10*j:10*(j+1)])-Counter(batch))
    return ids

def adjudicate(stage,seed,a,b,stats):
    ds=a['dataset'];mode=a['mode']
    assert b['dataset']==ds and b['mode']==mode
    pub=inspect(a,seed);clean=inspect(b,seed)
    valid=arr(ds+'.clean');test=arr(ds+'.pub')
    raw=arr(mode+'.history').reshape(3,400,200)[DATA.index(ds),seed-9000]
    mm=dict(stage=stage,**check(ds,mode,seed,pub),pub_cpu=a['cpu'],clean_cpu=b['cpu'],pub_wall=a['elapsed'],clean_wall=b['elapsed'])
    mm.update(first_proposal_divergence=next((i+1 for i,(p,c) in enumerate(zip(pub,clean)) if p!=c),0),
              matching_proposal_positions=sum(p==c for p,c in zip(pub,clean)),
              common_unique_codes=len(set(pub)&set(clean)),pub_unique=len(set(pub)),clean_unique=len(set(clean)))
    stats.append(mm)
    for t in (10,50,100,200):
        old=pub[:t];new=clean[:t]
        prior=archive(test,old)
        same=archive(valid,old)
        corrected=archive(valid,new)
        first=max(new,key=lambda i:valid[i])
        fixed=max(old,key=lambda i:valid[i])
        delta=test[prior]-test[corrected]
        reselect=test[prior]-test[same]
        proposals=test[same]-test[corrected]
        assert abs(delta-reselect-proposals)<1e-10 and reselect>=0
        if t==10:assert proposals==0
        yield dict(stage=stage,dataset=ds,mode=mode,seed=seed,step=t,
            history=float(raw[t-1]),published=float(test[prior]),reselected=float(test[same]),clean=float(test[corrected]),
            gap=float(delta),archive_gap=float(raw[t-1]-test[corrected]),selection_component=float(reselect),proposal_component=float(proposals),
            test_first_tie=float(test[first]),same_first_tie=float(test[fixed]),earliest_tie_gap=float(test[prior]-test[first]),
            changed=int(prior!=corrected),same_changed=int(prior!=same),tie_changed=int(corrected!=first),
            clean_val=float(valid[corrected]),old_val=float(valid[prior]),clean_val_gain=float(valid[corrected]-valid[prior]),
            pub_id=prior,fixed_id=same,clean_id=corrected,pub_key=codes(ds)[prior],fixed_key=codes(ds)[same],clean_key=codes(ds)[corrected])
def stage_data(stage):
    stats=[];measures=[]
    for seed in FROZEN[stage]:
        branch={}
        for role in ('pub','clean'):
            p=ROOT/'runs'/stage/role/f'{seed}.json'
            rec=json.loads(p.read_bytes())
            assert rec['seed']==seed and rec['role']==role and rec['cohort']==stage
            assert set(rec['read'])=={ds+'.'+suffix for ds in DATA for suffix in ('features',role)}
            assert len(rec['series'])==9
            branch[role]={(x['dataset'],x['mode']):x for x in rec['series']}
        for mode in MODES:
            for ds in DATA:
                measures.extend(adjudicate(stage,seed,branch['pub'][ds,mode],branch['clean'][ds,mode],stats))
    assert len(stats)==len(FROZEN[stage])*9 and len(measures)==4*len(stats)
    return measures,stats
def save_table(path,rows):
    import io
    f=io.StringIO(newline='')
    w=csv.DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader();w.writerows(rows)
    payload=f.getvalue().encode()
    if path.exists():assert path.read_bytes()==payload
    else:path.write_bytes(payload)
def tests():
    assert archive([1.,7.,7.],[0,1]+[0]*98+[2])==2
    assert archive([1.,7.,7.],[0]*100+[1,2])==1
    assert archive([1.,2.,3.],[1,0,2,1])==2
    print('Archive probes passed')
if __name__=='__main__':tests()
