"""Recompute the NAS-Bench-201 columns from the released Figure 2 score archive.

Run python -B -X utf8 replay_fig2.py with audit_fields.py in this directory.
Standard library only, Python 3.10+. Original programs are never imported.
Uses fixed local hashes. Does not need the sealed.csv or agent trials.
"""
import collections
import csv
import gc
import hashlib
import json
import math
import re
import statistics
from zipfile import ZipFile
from pathlib import Path
from audit_fields import load

BASE = Path(__file__).resolve().parent
DATA = BASE.parent.parent / 'nas_data'
OUT = BASE / 'replay'
SCORES = BASE / 'correlation_13proxies_all_benchmarks.zip'
ZC = DATA / 'zc_nasbench201.json'
TABLES = [('cifar10','c10','cifar10-valid',199), ('cifar100','c100','cifar100',200),
          ('ImageNet16-120','im','ImageNet16-120',200)]
NAMES = ['skip_connect','none','nor_conv_3x3','nor_conv_1x1','avg_pool_3x3']
PROXIES = ('epe_nas','fisher','flops','grad_norm','grasp','jacov','l2_norm','nwot',
           'params','plain','snip','synflow','zen')
SEEDS = range(9000,9010)

def check_file(path, expected):
    with path.open('rb') as handle:
        digest = hashlib.sha256()
        while piece := handle.read(1024*1024):
            digest.update(piece)
        if digest.hexdigest() != expected:
            raise ValueError(f'Data file replaced: {path.name}')

def arch_string(key):
    if not re.fullmatch(r'\([0-4](, [0-4]){5}\)', key):
        raise ValueError('Unexpected NB201 edge tuple')
    a,b,c,d,e,f = [NAMES[int(i)] for i in key[1:-1].split(', ')]
    return f'|{a}~0|+|{b}~0|{d}~1|+|{c}~0|{e}~1|{f}~2|'

def get_labels(data,name,code,dbname,vidx):
    curves = load(code + '.pickle')
    assert len(curves) == len(data) == 15625
    assert {arch_string(key) for key in data} == set(curves)
    valid = {}
    matched = collections.Counter()
    for arch, record in data.items():
        curve = curves[arch_string(arch)][dbname]['eval_acc1es']
        assert len(curve) == vidx+2
        valid[arch] = curve[vidx]
        assert all(map(math.isfinite, [record['val_accuracy'], curve[-1], curve[vidx]]))
        for slot in range(199,len(curve)):
            matched[slot] += (record['val_accuracy'] == curve[slot])
    assert matched[vidx+1] == len(data)
    return valid,dict(matched)

def ranks(values):
    # A tied group at positions a to b gets twice its midrank, a+b.
    ordered = sorted(values)
    rev = {x: i for i,x in enumerate(ordered)}
    rev2 = {x: i for i,x in enumerate(reversed(ordered))}
    return [rev[x]-rev2[x] for x in values]  # 2*midrank - (n+1)

def spearman(a,b):
    assert len(a)==len(b)
    ra,rb=ranks(a),ranks(b)
    return sum(x*y for x,y in zip(ra,rb))/math.sqrt(sum(x*x for x in ra)*sum(y*y for y in rb))

def save(name, rows):
    with (OUT / (name+'.csv')).open('w',encoding='utf-8',newline='') as h:
        wr=csv.DictWriter(h,fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)

def main():
    check_file(SCORES, '09491be8cfb1ad61a8f770a411885a786e0a2ec37cbe072cd8960dc264ca7e1d')
    check_file(ZC, '9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45')
    OUT.mkdir(exist_ok=True)
    obj=json.loads(ZC.read_bytes())
    report = {}
    summaries, details, positions = [], [], []
    with ZipFile(SCORES) as zipf:
        for name,code,dbname,vidx in TABLES:
            data=obj[name]
            valid, fields=get_labels(data,name,code,dbname,vidx)
            gc.collect()
            # Never use any validation/test labels as a join key.
            lookup = {}
            for arch, rec in data.items():
                key = tuple(rec[m]['score'] for m in PROXIES)
                assert all(map(math.isfinite,key)) and key not in lookup
                lookup[key]=arch
            assert len(lookup)==15625
            total=valid_equal=zc_equal=0
            seen=set()
            rho_errors=[]
            run_records=collections.defaultdict(list)
            for seed in SEEDS:
                records={}
                for m in PROXIES:
                    filename=f'correlation/nasbench201/{name}/{m}/{seed}/scores.json'
                    cfg, res=json.loads(zipf.read(filename))
                    assert cfg['dataset']==name and cfg['predictor']==m and int(cfg['seed'])==seed
                    records[m]=res
                given = records[PROXIES[0]]['full_ytest']
                assert len(given)==1000
                assert all(rec['full_ytest']==given for rec in records.values())
                packed = zip(*(records[m]['full_testpred'] for m in PROXIES),strict=True)
                keys=[lookup[tuple(scores)] for scores in packed]
                assert len(keys)==1000
                assert given == [data[arch]['val_accuracy'] for arch in keys]
                changed = [valid[arch] for arch in keys]
                positions.extend(dict(dataset=name,seed=seed,position=i,nb201_indices=k) for i,k in enumerate(keys))
                seen.update(keys)
                total+=len(given)
                valid_equal+=sum(a==b for a,b in zip(given,changed))
                zc_equal+=len(given)
                for m,rec in records.items():
                    score=rec['full_testpred']
                    original=spearman(given,score)
                    fixed=spearman(changed,score)
                    err=abs(original-rec['spearman'])
                    assert err<1e-12
                    rho_errors.append(err)
                    row=dict(dataset=name,proxy=m,seed=seed,source_rho=rec['spearman'],replayed_rho=original,
                             validation_rho=fixed,delta=fixed-original)
                    details.append(row)
                    run_records[m].append(row)
            for m,rows in run_records.items():
                mean=lambda k:statistics.fmean(r[k] for r in rows)
                x=[record[m]['score'] for record in data.values()]
                a=spearman(x,[record['val_accuracy'] for record in data.values()])
                b=spearman(x,[valid[k] for k in data])
                summaries.append(dict(dataset=name,proxy=m,source_rho=mean('source_rho'),
                    validation_rho=mean('validation_rho'),delta=mean('delta'),
                    delta_min=min(r['delta'] for r in rows),delta_max=max(r['delta'] for r in rows),
                    population_source_rho=a,population_valid_rho=b,population_delta=b-a))
            report[name]=dict(table_exact_matches_to_curve_slots=fields,unique_proxy_vectors=len(lookup),
                positions=total,unique_architectures=len(seen),matches_to_zc=zc_equal,
                matches_to_corrected=valid_equal,score_runs=len(rho_errors),max_abs_error=max(rho_errors))
            print(name,report[name],flush=True)
    # Compare directly with an independent two-decimal reading of Figure 2.
    with (BASE/'fig2_print.csv').open(encoding='utf8') as f:
        printed = {row['proxy']:row for row in csv.DictReader(f)}
    for row in summaries:
        assert printed[row['proxy']][row['dataset']]==format(row['source_rho'],'.2f')
    save('seeds',details)
    save('means',summaries)
    save('positions',positions)
    (OUT/'counts.json').write_text(json.dumps(report,indent=2),encoding='utf8')
if __name__=='__main__':
    main()
