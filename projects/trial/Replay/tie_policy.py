"""Exact final tie-policy sensitivity on fixed replayed histories.
No prediction or resampling. Only integer score counts enter the extremal calculation.
"""
from pathlib import Path
from functools import lru_cache
from collections import Counter
from itertools import permutations
from array import array
import random,csv,json,sys,hashlib,math,io
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from plan import plan
PLAN=json.loads((ROOT/'frozen.json').read_bytes())
assert PLAN==plan()
TABLES=json.loads((ROOT/'tables.json').read_bytes())
SETS=['gate','holdout','extension','calibration']
T={'cifar10':10000,'cifar100':5000,'ImageNet16-120':3000}
V={**T,'cifar10':25000}
M=['only_adj','only_zc','zc_and_adj']

def write(path,body):
    if path.exists():assert path.read_bytes()==body
    else:path.write_bytes(body)
def save(path,rows):
    f=io.StringIO(newline='')
    obj=csv.DictWriter(f,fieldnames=list(rows[0]));obj.writeheader();obj.writerows(rows)
    write(path,f.getvalue().encode('utf8'))
def get(ds,key):
    name=ds+'.'+key
    b=(ROOT/'tables'/name).read_bytes()
    assert sys.byteorder=='little' and hashlib.sha256(b).hexdigest()==TABLES[name]
    q=array('d');q.frombytes(b)
    assert len(q)==15625
    return q

def components(edges):
    seen={}
    for e,w in edges:
        for i in e:seen.setdefault(i,set()).update(e)
    pending=set(seen)
    while pending:
        src=min(pending);clique=set();stack=[src]
        while stack:
            v=stack.pop()
            if v in clique:continue
            clique.add(v);stack.extend(sorted(seen[v]-clique))
        pending-=clique
        yield tuple((e,w) for e,w in edges if e[0] in clique)

def value(t,eq,order):
    index={x:i for i,x in enumerate(order)}
    return sum(c*t[min(e,key=index.__getitem__)] for e,c in eq)
def optimize(t,plus,minus):
    # A single common order. Adjacent sets with identical members cancel algebraically.
    eq=Counter(tuple(sorted(e)) for e in plus);eq.subtract(tuple(sorted(e)) for e in minus)
    active=tuple(sorted((e,w) for e,w in eq.items() if len(e)>1 and w))
    fixed=sum(w*t[e[0]] for e,w in eq.items() if len(e)==1)
    nmax=0
    witnesses=[]
    for direction in (-1,1):
        @lru_cache(None)
        def solve(edges):
            if not edges:return 0,()
            ids=tuple(sorted({v for e,c in edges for v in e}))
            signs={w>0 for e,w in edges}
            if len(signs)==1:
                reverse=(True in signs)
                rank=tuple(sorted(ids,key=lambda i:t[i],reverse=reverse))
                return value(t,edges,rank),rank
            parts=list(components(edges))
            if len(parts)>1:
                vals=[solve(p) for p in parts]
                return sum(x for x,h in vals),sum((h for x,h in vals),())
            best=None
            for x in ids:
                remaining=tuple((e,c) for e,c in edges if x not in e)
                first=t[x]*sum(c for e,c in edges if x in e)
                later,rest=solve(remaining)
                score=first+later
                if best is None or score>best[0]:
                    rank=(x,)+rest
                    rank+=tuple(v for v in ids if v not in rank)
                    best=score,rank
            return best
        q=tuple((e,c*direction) for e,c in active)
        for part in components(q):nmax=max(nmax,len({i for e,c in part for i in e}))
        cost,rank=solve(q)
        assert len(rank)==len(set(rank)) and cost==value(t,q,rank)
        witnesses.append((fixed+cost*direction,rank,solve.cache_info().currsize))
    (lo,lo_order,n1),(hi,hi_order,n2)=witnesses
    assert lo<=hi
    return dict(lo=lo,hi=hi,largest_component=nmax,dp_states=max(n1,n2),
                low_order=lo_order,high_order=hi_order)
def probes():
    rng=random.Random(774)
    for z in range(120):
        n=rng.randrange(2,8);t=[rng.randrange(0,9) for _ in range(n)]
        def family():
            return [tuple(rng.sample(range(n),rng.randrange(1,1+min(n,5)))) for _ in range(rng.randrange(1,7))]
        a=family();b=family()
        opt=optimize(t,a,b)
        pairs=[(e,1) for e in a]+[(e,-1) for e in b]
        truth=[value(t,pairs,p) for p in permutations(range(n))]
        assert (min(truth),max(truth))==(opt['lo'],opt['hi'])
    print('120 exhaustive priority-policy probes passed',flush=True)

def branch(v,t,correct,ids):
    top=max(correct[i] for i in ids)
    tied=tuple(sorted({i for i in ids if correct[i]==top}))
    assert tied
    return tied

def calc(name):
    folder=ROOT/'results'/name
    raw=folder/'per_seed.csv'
    rec={(int(r['seed']),r['dataset'],r['mode']):r for r in csv.DictReader(raw.open(encoding='utf8')) if int(r['step'])==200}
    stages=SETS if name=='all' else SETS[:2] if name=='both' else [name]
    combos=[(st,seed) for st in stages for seed in PLAN[st]]
    n=len(combos)
    assert len(rec)==n*9
    actual={}
    for role in ('pub','clean'):
        for st,seed in combos:
            x=json.loads((ROOT/'runs'/st/role/(str(seed)+'.json')).read_bytes())
            assert (x['seed'],x['cohort'],x['role'])==(seed,st,role)
            for r in x['series']:
                actual[seed,r['dataset'],r['mode'],role]=r['ids']
    detail=[];ranges=[];witness=[];reselect=[]
    for ds in T:
        v=get(ds,'clean');t=get(ds,'pub')
        valid=[round(x*V[ds]/100) for x in v];test=[round(x*T[ds]/100) for x in t]
        assert max(abs(x*V[ds]/100-j) for x,j in zip(v,valid))<.001
        assert max(abs(x*T[ds]/100-j) for x,j in zip(t,test))<.001
        q={}
        def bound(what,mode,plus,minus,offset=0):
            z=optimize(test,plus,minus)
            scale=100/(T[ds]*n)
            row=dict(stage=name,dataset=ds,mode=mode,contrast=what,n=n,offset=offset,
                low_pp=(z['lo']+offset)*scale,high_pp=(z['hi']+offset)*scale,
                largest_component=z['largest_component'],states=z['dp_states'])
            ranges.append(row)
            witness.append(dict(**row,low_order=z['low_order'],high_order=z['high_order'],lo=z['lo'],hi=z['hi']))
        for mode in M:
            corrected=[];old=[];tt=0;delta=[];changes=0;ct=0;ot=0
            for st,seed in combos:
                row=rec[seed,ds,mode]
                pub=actual[seed,ds,mode,'pub'];clean=actual[seed,ds,mode,'clean']
                win_t=int(row['pub_id']);win_v=int(row['clean_id']);win_old=int(row['fixed_id'])
                assert t[win_t]==max(t[i] for i in pub)
                assert v[win_old]==max(v[i] for i in pub)
                assert v[win_v]==max(v[i] for i in clean)
                tt+=test[win_t]
                a=branch(v,t,valid,clean);b=branch(v,t,valid,pub)
                assert win_v in a and win_old in b
                corrected.append(a);old.append(b)
                ct+=len(a)>1;ot+=len(b)>1
                delta.append(test[win_old]-test[win_v])
                changes+=win_old!=win_v
                for who,tied,selected in (('clean',a,win_v),('reselect',b,win_old)):
                    if len(tied)>1:
                        detail.append(dict(stage=st,seed=seed,dataset=ds,mode=mode,role=who,
                             selected=selected,correct_valid=valid[selected],size=len(tied),max_minus_min_pp=(max(test[i] for i in tied)-min(test[i] for i in tied))*100/T[ds],
                             tied_ids='|'.join(str(i) for i in tied),
                             counts='|'.join(str(test[i]) for i in tied),
                             raw_valid='|'.join(repr(v[i]) for i in tied)))
            q[mode]=corrected,old,tt
            bound('full',mode,corrected,[])
            bound('published_minus_full',mode,[],corrected,tt)
            bound('reselect_minus_full',mode,old,corrected)
            lim=T[ds];sign=lambda x:(x>0)-(x<0)
            reselect.append(dict(stage=name,dataset=ds,mode=mode,n=n,clean_ties=ct,old_ties=ot,
                winner_changes=changes,positive=sum(x>0 for x in delta),negative=sum(x<0 for x in delta),
                equal=sum(x==0 for x in delta),mean_pp=sum(delta)*100/(n*lim),
                mean_absolute_pp=sum(abs(i) for i in delta)*100/(n*lim),
                min_pp=min(delta)*100/lim,max_pp=max(delta)*100/lim,
                abs_ge_half=sum(abs(i)*200>=lim for i in delta),abs_ge_one=sum(abs(i)*100>=lim for i in delta)))
        for m in M[1:]:
            pos=q[m][0];neg=q[M[0]][0];diff=q[m][2]-q[M[0]][2]
            bound('over_adj',m,pos,neg)
            bound('change_over_adj',m,pos,neg,-diff)
    save(folder/'rerank.csv',reselect)
    save(folder/'tie_ranges.csv',ranges)
    write(folder/'tie_witness.json',json.dumps(witness,indent=2).encode())
    if detail:save(folder/'ties.csv',detail)
    print(name,'ties',len(detail),'max component',max(x['largest_component'] for x in ranges),'max states',max(x['states'] for x in ranges))
if __name__=='__main__':
    for x in sys.argv[1:]:
        if x=='test':probes()
        else:calc(x)
