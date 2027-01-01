"""Independent cross-check of the Figure 2 NAS-Bench-201 columns.
Join on four score channels, audit the other nine, recompute with SciPy."""
import os
for env in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[env]='1'
import csv,hashlib,json,statistics,zipfile
from pathlib import Path
from scipy.stats import spearmanr
from check_nb201 import ROOT, SPLITS, digest, ZC_SHA
STORE=ROOT/'evidence'
PUBLIC=ROOT.parent/'literature/nas'
REPORT=PUBLIC/'correlation_13proxies_all_benchmarks.zip'
FINGER=('fisher','snip','l2_norm','plain')
def load_csv(p):
    with p.open(encoding='utf8') as f:return list(csv.DictReader(f))
def go():
    assert digest(REPORT)=='09491be8cfb1ad61a8f770a411885a786e0a2ec37cbe072cd8960dc264ca7e1d'
    pub=ROOT.parent/'nas_data/zc_nasbench201.json'
    assert digest(pub)==ZC_SHA
    fixed=STORE/'zc_nasbench201.validation.json'
    assert digest(fixed)=='ff142d9f5dad23cab0ec1a7b9f5328acba9d20adeda57e524ea0d92b6a6f1f48'
    # Load only the correction targets for comparison.
    corrected={ds:{k:rec['val_accuracy'] for k,rec in value.items()} for ds,value in json.loads(fixed.read_bytes()).items() if ds in {r[0] for r in SPLITS.values()}}
    zc=json.loads(pub.read_bytes())
    hits={(v['dataset'],v['zc_key']):int(v['val_hits']) for v in load_csv(STORE/'search.csv')}
    print_cells={v['proxy']:v for v in load_csv(PUBLIC/'fig2_print.csv')}
    ref={(v['dataset'],v['proxy']):float(v['validation_rho']) for v in load_csv(PUBLIC/'replay/means.csv')}
    names=list(print_cells);assert len(names)==13
    res=[];errors=[];label_count=0
    with zipfile.ZipFile(REPORT) as files:
        for spec in SPLITS.values():
            ds=spec[0];data=zc[ds]
            keymap={tuple(v[t]['score'] for t in FINGER):k for k,v in data.items()}
            assert len(keymap)==15625
            agg={k:[] for k in names}
            for seed in range(9000,9010):
                records={m:json.loads(files.read('correlation/nasbench201/%s/%s/%d/scores.json'%(ds,m,seed)))[1] for m in names}
                keys=[keymap[sig] for sig in zip(*(records[m]['full_testpred'] for m in FINGER),strict=True)]
                assert len(keys)==1000
                origin=[data[x]['val_accuracy'] for x in keys]
                raw=[corrected[ds][x] for x in keys]
                integer=[hits[ds,x] for x in keys]
                for m,r in records.items():
                    score=r['full_testpred']
                    assert score==[data[x][m]['score'] for x in keys]
                    assert r['full_ytest']==origin
                    vals=[float(spearmanr(score,y).statistic) for y in [origin,raw,integer]]
                    errors.append(abs(vals[0]-r['spearman']))
                    agg[m].append(vals)
                label_count+=len(keys)
            for m in names:
                u,v,w=map(statistics.fmean,zip(*agg[m]))
                assert round(u,2)==float(print_cells[m][ds]) and abs(v-ref[ds,m])<1e-12
                res.append(dict(dataset=ds,proxy=m,printed=print_cells[m][ds],source=u,validation_raw=v,validation_hits=w,
                    raw_delta=v-u,hits_delta=w-u,tie_delta=w-v))
    print('groups',len(errors),'labels',label_count,'max error',max(errors),'cells',len(res),'max tie shift',max(abs(r['tie_delta']) for r in res))
    assert len(errors)==390 and len(res)==39 and label_count==30000 and max(errors)<1e-12
    with (STORE/'figure2_scipy.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(res[0]));w.writeheader();w.writerows(res)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path,default=STORE)
    STORE=parser.parse_args().evidence
    go()
