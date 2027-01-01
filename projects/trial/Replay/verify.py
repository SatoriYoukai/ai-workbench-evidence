"""Independently verify 200-step histories using only stdlib and pinned tables."""
from pathlib import Path
from array import array
from itertools import accumulate
from statistics import median
from math import fsum,comb
import csv,hashlib,json,random,sys
ROOT=Path(__file__).resolve().parent
FROZEN='5c7ad4c9421192698bd8b43c23787d8064fd25f5542ec232c684fb8fc9a82aa4'
DATA=['cifar10','cifar100','ImageNet16-120']
MODES=['only_adj','only_zc','zc_and_adj']
TIME=[10,50,100,200]
ALL=['gate','holdout','extension','calibration']
def sha(b):return hashlib.sha256(b).hexdigest()
def check(condition,*context):
    if not condition:raise ValueError('verification failure '+repr(context))
def stage_names(name):
    if name=='all':return ALL
    if name=='both':return ALL[:2]
    check(name in ALL,name)
    return [name]
def getplan():
    b=(ROOT/'frozen.json').read_bytes()
    check(sha(b)==FROZEN,'protocol digest')
    obj=json.loads(b)
    for p,ref in obj['files'].items():
        check(sha((ROOT/p).read_bytes())==ref,p)
    seeds=sorted(range(9001,9400),key=lambda i:sha(('NB201-20270101-1/'+str(i)).encode()))
    check([9000]==obj['calibration'] and obj['gate']==seeds[:64] and obj['holdout']==seeds[64:128] and obj['extension']==seeds[128:],'cohorts')
    return obj
def tables():
    manifest=json.loads((ROOT/'tables.json').read_bytes())
    data={}
    for name,ref in manifest.items():
        b=(ROOT/'tables'/name).read_bytes()
        check(sha(b)==ref,'table hash',name)
        if name.endswith('.ids'):data[name]=b.decode().splitlines()
        elif not name.endswith('.features'):
            data[name]=array('f' if name.endswith('.history') else 'd')
            data[name].frombytes(b)
            if sys.byteorder!='little':data[name].byteswap()
    return data
def read_csv(p):
    with p.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def keyed(rows,*keys):
    out={tuple(row[k] for k in keys):row for row in rows}
    check(len(rows)==len(out),'duplicate rows',keys)
    return out
def close(a,b,*reason):check(abs(float(a)-float(b))<1e-10,a,b,*reason)

def winner(val,ids):
    pool=[]
    for i in ids:
        if len(pool)<100:pool.append(i)
        else:
            slot=next((j for j,k in enumerate(pool) if val[i]>val[k]),None)
            if slot is not None:pool[slot]=i
    best=max(val[i] for i in ids)
    return next(i for i in pool if val[i]==best)
def test_p(x):
    n=sum(t!=0 for t in x);m=sum(t<0 for t in x)
    return min(1,2*sum(comb(n,i) for i in range(min(m,n-m)+1))/(2**n))
def check_candidates(stream,ids):
    check(len(ids)==200 and ids[:10]==stream[0],'first batch')
    for j in range(1,20):
        options=stream[j].copy()
        for k in ids[10*j:10*(j+1)]:
            check(type(k)==int and k in options,'candidate outside batch',k)
            options.remove(k)
def parse(path,stage,seed,branch,stream):
    rec=json.loads(path.read_bytes())
    check((rec['cohort'],rec['seed'],rec['role'])==(stage,seed,branch),'branch',path)
    check(rec['read']==sorted(d+'.'+s for d in DATA for s in (branch,'features')),'read tables',path)
    rows={(v['dataset'],v['mode']):v['ids'] for v in rec['series']}
    check(len(rec['series'])==len(rows)==9,'settings')
    for ids in rows.values():check_candidates(stream,ids)
    return rows
def check_row(row,pub,clean,test,val,keys,h):
    a=winner(test,pub);b=winner(val,pub);c=winner(val,clean)
    for k,i in [('pub',a),('fixed',b),('clean',c)]:
        check(int(row[k+'_id'])==i and row[k+'_key']==keys[i],'winner',k)
    tt,tv,vv=[test[i] for i in (a,b,c)]
    for k,z in dict(history=h,published=tt,reselected=tv,clean=vv,gap=tt-vv,
         selection_component=tt-tv,proposal_component=tv-vv,clean_val=val[c],old_val=val[a],
         archive_gap=h-vv,changed=a!=c,same_changed=a!=b).items():close(row[k],z,k)
    return tt,tv,vv
def digest(ids):
    return sha(json.dumps(ids,separators=(',',':')).encode())

def verify(name,archive):
    root=ROOT/'reference' if archive else ROOT
    logs=root/'runs';records=root/'results'/name
    plan=getplan()
    source=tables()
    row=keyed(read_csv(records/'per_seed.csv'),'seed','dataset','mode','step')
    replay=keyed(read_csv(records/'reproduction.csv'),'seed','dataset','mode')
    stats=keyed(read_csv(records/'absolute.csv'),'dataset','mode','step')
    relative=keyed(read_csv(records/'relative.csv'),'dataset','mode','step')
    report={'cohort':name,'trajectories':0,'mismatched_trajectories':0,'mismatched_points':0,
            'mismatched_final':0,'max_abs_pp':0,'pub':[],'clean':[]}
    totals={k:[] for k in stats}
    seeds=[(part,seed) for part in stage_names(name) for seed in plan[part]]
    check(len(row)==len(seeds)*36 and len(replay)==len(seeds)*9 and len(stats)==36 and len(relative)==24,'sizes',name)
    for part,seed in seeds:
        rng=random.Random(seed)
        stream=[[rng.randrange(15625) for _ in range(z)] for z in [10]+[100]*19]
        run={k:parse(logs/part/k/(str(seed)+'.json'),part,seed,k,stream) for k in ('pub','clean')}
        for j,d in enumerate(DATA):
            test=source[d+'.pub'];val=source[d+'.clean'];keys=source[d+'.ids']
            for m in MODES:
                pub=run['pub'][d,m];v=run['clean'][d,m]
                report['pub'].append(digest(pub));report['clean'].append(digest(v))
                offset=(400*j+seed-9000)*200
                hist=source[m+'.history'][offset:offset+200]
                obs=array('f',accumulate((test[i] for i in pub),max))
                mismatch=[i for i in range(200) if obs[i]!=hist[i]]
                error=max(abs(a-b) for a,b in zip(obs,hist))
                rr=replay[str(seed),d,m]
                check(int(rr['mismatch'])==len(mismatch),'mismatch count',seed,d,m)
                check(int(rr['first_mismatch'])==(mismatch[0]+1 if mismatch else 0),'first mismatch')
                close(rr['maximum_error_pp'],error)
                report['trajectories']+=1
                report['mismatched_trajectories']+=bool(mismatch)
                report['mismatched_points']+=len(mismatch)
                report['max_abs_pp']=max(report['max_abs_pp'],error)
                report['mismatched_final']+=obs[-1]!=hist[-1]
                for t in TIME:
                    k=d,m,str(t)
                    line=row[(str(seed),)+k]
                    totals[k].append(check_row(line,pub[:t],v[:t],test,val,keys,hist[t-1]))
    for k,triples in totals.items():
        d,m,t=k
        n=len(triples)
        mean=lambda x:fsum(x)/n
        delta=[tt-vv for tt,tv,vv in triples]
        for field,score in dict(mean=mean(delta),median=median(delta),
            selection_component=mean(tt-tv for tt,tv,vv in triples),
            proposal_component=mean(tv-vv for tt,tv,vv in triples),
            p_two_sided=test_p(delta)).items():close(stats[k][field],score,k,field)

        if m==MODES[0]:continue
        ref=totals[d,MODES[0],t]
        old=[a[0]-b[0] for a,b in zip(triples,ref)]
        new=[a[2]-b[2] for a,b in zip(triples,ref)]
        change=[a-b for a,b in zip(new,old)]
        for field,score in dict(old_mean=mean(old),clean_mean=mean(new),mean=mean(change),
            median=median(change),p_two_sided=test_p(change)).items():close(relative[k][field],score,k,field)
    for key in ['pub','clean']:
        report[key+'_sequences_sha256']=digest(report.pop(key))
    report.update(points=200*report['trajectories'],n_seeds=len(seeds))
    target=records/'verify.json'
    b=json.dumps(report,indent=2).encode()
    if target.exists():check(target.read_bytes()==b,target)
    elif archive:raise ValueError('missing archive proof file: '+str(target))
    else:target.write_bytes(b)
    print(json.dumps(report),flush=True)
    return report
if __name__=='__main__':
    args=sys.argv[1:]
    if not args:raise SystemExit('Use [--archive] gate holdout both extension calibration all')
    archived=args[0]=='--archive'
    for name in args[int(archived):]:
        r=verify(name,archived)
        target=ROOT/'reference'/'results'/name/'verify.json'
        if not archived and target.is_file():
            expected=json.loads(target.read_bytes())
            for key in ('pub_sequences_sha256','clean_sequences_sha256'):
                print(name,key,'matches archived proposal IDs:',r[key]==expected[key])
