"""Audit strict record updates in released BANANAS histories, without fitting a surrogate.
Only observed first attainments are identifiable. Candidate pools do not say which ten
models were selected, or which later ties were considered. No alternative search is run.
"""
import collections
import csv
import itertools
import json
import random
import re
import statistics
import zipfile
from audit_search import BASE, FILES, read_inert, read_labels, float32, OUT, check_file, DATASETS, ZC
from replay_fig2 import save

CONFIG = BASE / 'orig' / 'configs' / 'bananas500.zip'
STATS = BASE / 'bananas.zip'
MODES = dict(only_adj='only_adjacency', only_zc='only_zc', zc_and_adj='zc_and_adjacency')
SEEDS = range(9000,9400)

def check_configs():
    check_file(CONFIG,'1a320c1497a89ab56462ea1a1ac3de5e4ce5e5d7b5654649081c92bb36a6eaa8')
    with zipfile.ZipFile(CONFIG) as z:
        for mode,ds,seed in itertools.product(MODES.values(),DATASETS,SEEDS):
            name=f'{mode}/bananas/nasbench201-9000/{ds}/config_{seed}.yaml'
            raw = z.read(name).decode('utf8')
            wanted={'config_type':mode,'dataset':ds,'optimizer':'bananas','seed':str(seed),
                'acq_fn_optimization':'random_sampling','epochs':'500','k':'10',
                'num_candidates':'100','num_init':'10'}
            for k,v in wanted.items():
                found=re.findall(r'^ *'+re.escape(k)+r': (\S+)$',raw,flags=re.M)
                assert found and set(found)=={v}

def compare_32(mode, ds, hist):
    matching=total=0
    with zipfile.ZipFile(STATS) as z:
        for member in z.namelist():
            if member.startswith(f'{MODES[mode]}/nasbench201/{ds}/') and member.endswith('/errors.json'):
                cfg,r=json.loads(z.read(member))
                total+=1
                scores=[float32(x) for x in r['valid_acc']]
                matching+=int(hist[int(cfg['search']['seed'])]==scores)
    return total,matching

def sample_pools(keys,seed):
    rng=random.Random(seed)
    first=[rng.choice(keys) for _ in range(10)]
    batches=[set(rng.choice(keys) for _ in range(100)) for _ in range(49)]
    return first,batches

def scan(mode,ds,hist,valid,test):
    keys=list(test)
    assert keys==list(valid)
    counts=collections.Counter()
    endpoints=[]
    evidence=[]
    first_changes=0
    full_support=set(valid.values())
    # Avoid reliance on float32 distinctions near equal values.
    valid_rounded=set(round(x*1000) for x in full_support)
    for seed,trajectory in sorted(hist.items()):
        first,batches=sample_pools(keys,seed)
        _,other=sample_pools(keys,9000+(seed-9000+1)%400)
        assert list(itertools.accumulate((test[k] for k in first),max))==trajectory[:10]
        counts['init_match_test']+=1
        counts['init_match_valid']+=int(list(itertools.accumulate((valid[k] for k in first),max))==trajectory[:10])
        counts['outside_valid_rounded_runs_200']+=int(any(round(v*1000) not in valid_rounded for v in trajectory[:200]))
        rec=[0]+[i for i in range(1,500) if trajectory[i]>trajectory[i-1]]
        for idx in rec:
            if idx<10:
                continue
            score=trajectory[idx]
            b=idx//10-1
            pool=batches[b]
            test_match={k for k in pool if test[k]==score}
            valid_match={k for k in pool if valid[k]==score}
            offseed=any(test[k]==score for k in other[b])
            counts['updates']+=1
            counts['updates_with_test']+=bool(test_match)
            counts['unique_test']+=(len(test_match)==1)
            counts['updates_with_valid']+=bool(valid_match)
            counts['updates_offseed']+=offseed
            counts['updates_before_201']+=(idx<200)
            counts['updates_before_201_unique']+=(len(test_match)==1 and idx<200)
            evidence.append(dict(mode=mode,dataset=ds,seed=seed,step=idx+1,score=score,
                n_test=len(test_match),n_valid=len(valid_match),offseed_has_test=int(offseed),
                test_candidates=' | '.join(sorted(test_match))))
        for cutoff in (200,500):
            idx=max(t for t in rec if t<cutoff)
            score=trajectory[idx]
            pool=[first[idx]] if idx<10 else batches[idx//10-1]
            candidates={k for k in pool if test[k]==score}
            if not candidates:
                continue
            # Bound only the first achiever of the final record, not all ties.
            ys=[valid[k] for k in candidates]
            endpoints.append(dict(mode=mode,dataset=ds,seed=seed,endpoint=cutoff,record_step=idx+1,
                score=score,n_first_ids=len(ys),first_valid_low=min(ys),first_valid_high=max(ys)))
    counts['small_archive_total'],counts['small_archive_equal']=compare_32(mode,ds,hist)
    print(mode,ds,dict(counts),flush=True)
    return dict(counts), evidence, endpoints

def main():
    check_configs()
    # Data in the commit which introduced the BANANAS plotting arrays
    # must have the same values AND key order as the current download.
    old=BASE/'upload'/'naslib'/'data'/'zc_nasbench201.json.txt'
    joint=BASE/'joint'/'naslib'/'data'/'zc_nasbench201.json.txt'
    check_file(old, '46b33b5c3b8ed7cc0bacc717a71b7b2b65a6aa6b178e213ad6e0759d36a0dee3')
    check_file(joint,'9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45')
    historic=json.loads(old.read_bytes())
    today=json.loads(ZC.read_bytes())
    for ds in DATASETS:
        assert historic[ds]==today[ds] and list(historic[ds])==list(today[ds])
    del historic,today
    check_file(STATS,'29af6edca4b9614d5f2899dae879d64487c9aaccd026a9f6b6473423b3023fe0')
    valid,test=read_labels()
    summaries=[]
    all_rows=[]
    all_endpoints=[]
    OUT.mkdir(exist_ok=True)
    for mode,digest in FILES:
        histories=read_inert(mode,digest)
        for ds in DATASETS:
            records,rows,ends=scan(mode,ds,histories[ds],valid[ds],test[ds])
            summaries.append(dict(mode=mode,dataset=ds,**records))
            all_rows.extend(rows)
            all_endpoints.extend(ends)
    assert all(row['updates']==row['updates_with_test'] for row in summaries)
    assert all(row['small_archive_total']==row['small_archive_equal']==32 for row in summaries)
    assert len(all_endpoints)==7200
    save('updates',all_rows)
    save('updates_summary',summaries)
    save('first_attainments',all_endpoints)
    print('total',len(all_rows),'endpoints',len(all_endpoints))

if __name__=='__main__':
    main()
