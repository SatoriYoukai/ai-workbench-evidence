"""Additional decomposition order, rounding, and proposal overlap checks."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inference import *
def run(name,stages):
    dest=ROOT/'results'/name
    m=list(csv.DictReader((dest/'per_seed.csv').open(encoding='utf8')))
    marked={(r['stage'],int(r['seed']),r['dataset'],r['mode']):r for r in m if int(r['step'])==200}
    rows=[];summary=[]
    for stage in stages:
        for seed in FROZEN[stage]:
            branches={}
            for role in ['pub','clean']:
                p=ROOT/'runs'/stage/role/f'{seed}.json'
                branches[role]={(x['dataset'],x['mode']):x['ids'] for x in json.loads(p.read_bytes())['series']}
            for ds in DATA:
                clean=arr(ds+'.clean');held=arr(ds+'.pub')
                nv=25000 if ds=='cifar10' else NS[ds];nt=NS[ds]
                v_round=np.rint(clean*nv/100).astype(int)
                t_round=np.rint(held*nt/100).astype(int)
                for mode in MODES:
                    pub=branches['pub'][ds,mode];v=branches['clean'][ds,mode]
                    r=marked[stage,seed,ds,mode]
                    TT,TV,VV=[float(r[f]) for f in ('published','reselected','clean')]
                    VT=float(max(held[x] for x in v))
                    sel_old=TT-TV;sel_new=VT-VV
                    pr_old=TV-VV;pr_new=TT-VT
                    shap_sel=(sel_old+sel_new)/2;shap_prop=(pr_old+pr_new)/2
                    assert sel_old>=0 and sel_new>=0 and abs(shap_sel+shap_prop-(TT-VV))<1e-9
                    assert abs(sel_old-float(r['selection_component']))<1e-9
                    assert abs(pr_old-float(r['proposal_component']))<1e-9
                    earliest=held[max(v,key=lambda i:clean[i])]
                    assert float(earliest)==float(r['test_first_tie'])
                    count_test=t_round[archive(v_round,v)]*100/nt
                    count_gap=max(t_round[i] for i in pub)*100/nt-count_test
                    inter=len(set(pub)&set(v));uni=len(set(pub)|set(v))
                    first_diff=next((j for j in range(1,20) if set(pub[j*10:j*10+10])!=set(v[j*10:j*10+10])),0)
                    rows.append(dict(stage=stage,seed=seed,dataset=ds,mode=mode,TT=TT,TV=TV,VT=VT,VV=VV,
                        selection_old=sel_old,selection_new=sel_new,feedback_final_validation=pr_old,feedback_final_test=pr_new,
                        average_selection=shap_sel,average_feedback=shap_prop,correct_count_gap=count_gap,
                        precision_shift=count_gap-(TT-VV),first_tie_shift=float(earliest)-VV,
                        first_set_change=first_diff,common_set=inter,union_set=uni,overlap=inter/uni,
                        position_matches=sum(a==b for a,b in zip(pub,v))))

    for ds in DATA:
        for mode in MODES:
            vals=[r for r in rows if r['mode']==mode and r['dataset']==ds]
            nums={key:math.fsum(float(x[key]) for x in vals)/len(vals) for key in list(vals[0])[4:]}
            del nums['first_set_change']
            summary.append(dict(stage=name,dataset=ds,mode=mode,n=len(vals),**nums,
                first_batch_set_changes=sum(x['first_set_change']==1 for x in vals),
                any_set_changes=sum(x['first_set_change']>0 for x in vals),
                maximum_abs_tie_shift=max(abs(x['first_tie_shift']) for x in vals),
                maximum_abs_precision_shift=max(abs(x['precision_shift']) for x in vals)))
    save_table(dest/'decomposition.csv',rows);save_table(dest/'decomposition_means.csv',summary)
if __name__=='__main__':
    for name in sys.argv[1:]:
        stages=['gate','holdout'] if name=='both' else ['gate','holdout','extension','calibration'] if name=='all' else [name]
        run(name,stages)
