"""Fixed-prefix counterfactual only. Never extends the search past initialization.
Run audit_records.py first. The archived post-choice record must agree for every
seed and all three modes, otherwise this script stops before computing alternatives.
"""
import csv
import itertools
import random
import statistics
from replay_fig2 import TABLES, OUT, save, arch_string, check_file, ZC
from audit_fields import load
from audit_search import FILES, float32
import json

SEEDS=range(9000,9400)

def main():
    records=list(csv.DictReader((OUT/'updates_summary.csv').open(encoding='utf8')))
    assert {(r['mode'],r['dataset']) for r in records}=={(m,d) for m,h in FILES for d,*_ in TABLES}
    assert all(int(r['init_match_test'])==400 for r in records)
    check_file(ZC,'9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45')
    zc=json.loads(ZC.read_bytes())
    numbers={'cifar10':(25000,10000),'cifar100':(5000,5000),'ImageNet16-120':(3000,3000)}
    rows=[]
    summaries=[]
    initials=[]
    for ds,code,nam,index in TABLES:
        curves=load(code+'.pickle')
        keys=list(zc[ds])
        for seed in SEEDS:
            gen=random.Random(seed)
            pool=[gen.choice(keys) for _ in range(10)]
            y=[curves[arch_string(a)][nam]['eval_acc1es'] for a in pool]
            val=[v[index] for v in y]
            test=[v[-1] for v in y]
            assert test==[zc[ds][k]['val_accuracy'] for k in pool]
            for pos,key in enumerate(pool):
                initials.append(dict(dataset=ds,seed=seed,step=pos+1,architecture=key))
            for size in range(1,11):
                for variant in ['raw','counts']:
                    nv,nt=numbers[ds]
                    v=val if variant=='raw' else [round(x*nv/100)*100/nv for x in val]
                    t=test if variant=='raw' else [round(x*nt/100)*100/nt for x in test]
                    # max(..., key=...) preserves the earliest maximizer.
                    j=max(range(size),key=lambda n:t[n])
                    i=max(range(size),key=lambda n:v[n])
                    rows.append(dict(dataset=ds,seed=seed,steps=size,precision=variant,
                        test_argmax=j+1,validation_argmax=i+1,
                        changed=int(pool[i]!=pool[j]),test_if_test_selected=t[j],
                        test_if_valid_selected=t[i],gap_pp=t[j]-t[i],
                        tied_test=int(t[:size].count(t[j])>1),tied_valid=int(v[:size].count(v[i])>1)))
        del curves
        for size,variant in itertools.product(range(1,11),('raw','counts')):
            z=[r for r in rows if r['dataset']==ds and r['steps']==size and r['precision']==variant]
            assert len(z)==400
            mean=lambda k:statistics.fmean(r[k] for r in z)
            n=lambda k:sum(r[k] for r in z)
            row=dict(dataset=ds,steps=size,precision=variant,n=len(z),changed=n('changed'),
                tied_test=n('tied_test'),tied_valid=n('tied_valid'),
                test_if_test_selected=mean('test_if_test_selected'),
                test_if_valid_selected=mean('test_if_valid_selected'),gap_pp=mean('gap_pp'),
                median_gap=statistics.median(r['gap_pp'] for r in z),
                positive_gap=sum(r['gap_pp']>1e-5 for r in z),
                gap_ge_1pp=sum(r['gap_pp']>=1-1e-5 for r in z),
                max_gap=max(r['gap_pp'] for r in z))
            if size==10:
                print(row,flush=True)
            summaries.append(row)
    save('init_draws',initials)
    save('init_contrast',rows)
    save('init_summary',summaries)

if __name__=='__main__':
    main()
