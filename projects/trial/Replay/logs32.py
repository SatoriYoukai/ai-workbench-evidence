"""Compare 32 source training-log seeds with plotting arrays and replay."""
from pathlib import Path
from itertools import accumulate
import json,zipfile,csv,sys,hashlib,io,struct,math
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from verify import getplan,tables,stage_names,DATA,MODES
BANANAS='29af6edca4b9614d5f2899dae879d64487c9aaccd026a9f6b6473423b3023fe0'
def fp(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def save(p,b):
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def inspect(name,reference):
    archive=ROOT.parent/'literature/nas/bananas.zip'
    h=hashlib.sha256()
    with archive.open('rb') as inp:
        while b:=inp.read(524288):h.update(b)
    assert h.hexdigest()==BANANAS
    d=tables();frozen=getplan()
    root=ROOT/'reference' if reference else ROOT
    names={'only_adjacency':'only_adj','only_zc':'only_zc','zc_and_adjacency':'zc_and_adj'}
    catalog={s:p for p in stage_names(name) for s in frozen[p]}
    supports={(ds,s):set(d[ds+'.'+s]) for ds in DATA for s in ('pub','clean')}
    records=[];look=set();matches=0;points=0;failures=0;disjoint=0
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            p=item.filename
            if '/nasbench201/' not in p or not p.endswith('/errors.json'):continue
            alias,bench,ds,opt,i,*rest=p.split('/')
            mode=names[alias];seed=int(i)
            key=ds,mode,seed
            assert key not in look and bench=='nasbench201' and ds in DATA and 9000<=seed<9032
            look.add(key)
            config,events=json.loads(z.read(item))
            assert config['config_type']==alias and config['dataset']==ds and config['optimizer']=='bananas'
            settings=config['search']
            for k,v in dict(epochs=500,k=10,num_init=10,num_ensemble=1,num_candidates=100,seed=seed,
                            acq_fn_type='its',predictor_type='xgb',acq_fn_optimization='random_sampling').items():
                assert settings[k]==v,(k,v,settings[k])
            values=events['valid_acc'];test=events['test_acc']
            assert len(values)==len(test)==500 and all(math.isfinite(a) for a in values)
            assert all(a<=b for a,b in zip(values,values[1:]))
            offset=(DATA.index(ds)*400+seed-9000)*200
            origin=d[mode+'.history'][offset:offset+200]
            from_plot=sum(float(r)==fp(t) for r,t in zip(origin,values))
            pub_exact=sum(t in supports[ds,'pub'] for t in values)
            val_exact=sum(t in supports[ds,'clean'] for t in values)
            never=any(t not in supports[ds,'clean'] for t in values[:200])
            disjoint+=never
            row=dict(seed=seed,dataset=ds,mode=mode,all_test_entries_minus_one=all(t==-1 for t in test),
                     plot_matches_fp32_first_200=from_plot,in_test_fp64_all_500=pub_exact,
                     in_valid_fp64_all_500=val_exact,outside_valid_first_200=never,
                     cohort=catalog.get(seed,''),replay_matches_fp64_first_200='',replay_max_abs_error_pp='')
            if seed in catalog:
                query=json.loads((root/'runs'/catalog[seed]/'pub'/(str(seed)+'.json')).read_bytes())
                sequence=next(s['ids'] for s in query['series'] if s['dataset']==ds and s['mode']==mode)
                reproduced=list(accumulate((d[ds+'.pub'][i] for i in sequence),max))
                assert len(reproduced)==200
                equal=sum(x==y for x,y in zip(values,reproduced))
                row['replay_matches_fp64_first_200']=equal
                row['replay_max_abs_error_pp']=max(abs(x-y) for x,y in zip(values,reproduced))
                matches+=equal;points+=200;failures+=equal!=200
            records.append(row)
    assert len(records)==288
    summary=dict(scope=name,source_logs=len(records),source_test_missing=sum(r['all_test_entries_minus_one'] for r in records),
                  plotted_matches=sum(r['plot_matches_fp32_first_200'] for r in records),
                  published_exact=sum(r['in_test_fp64_all_500'] for r in records),
                  valid_exact=sum(r['in_valid_fp64_all_500'] for r in records),outside_valid_runs=disjoint,
                  replay_n=points,replay_matches=matches,replay_run_mismatches=failures)
    buf=io.StringIO(newline='')
    w=csv.DictWriter(buf,fieldnames=list(records[0]))
    w.writeheader()
    w.writerows(sorted(records,key=lambda z:(z['dataset'],z['mode'],z['seed'])))
    p=root/'results'/name
    save(p/'logs32.csv',buf.getvalue().encode())
    save(p/'logs32.json',json.dumps(summary,indent=2).encode())
    print(json.dumps(summary))
if __name__=='__main__':
    for k in sys.argv[1:]:
        if k!='--archive':inspect(k,'--archive' in sys.argv)
