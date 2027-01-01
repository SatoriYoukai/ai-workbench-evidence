"""Exact finite-population effect of a leaked scoring field. No simulated draws.
One common deterministic tie order, with its reversal as a sensitivity check.
All counts and weighted sums are integer until displayed percentages."""
from pathlib import Path
from collections import defaultdict
from fractions import Fraction
import collections,csv,hashlib,itertools,json,math
ROOT=Path(__file__).resolve().parent
def table(file):
    with file.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def curves(root):
    tests={(r['dataset'],r['arch']):(int(r['test_hits']),int(r['test_n'])) for r in table(root/'held_out.csv')}
    x=defaultdict(dict)
    for r in table(root/'search.csv'):
        a=r['dataset'];s=r['arch'];test,nt=tests[a,s]
        x[a][s]=(int(r['val_hits']),test,int(r['val_n']),nt)
    return x
def weights(n,k,replace=False):
    # w[b] counts k-sets (or ordered samples) whose best item has b strictly worse alternatives.
    if replace:
        den=n**k
        vals=[i**k for i in range(n+1)]
        w=[b-a for a,b in zip(vals,vals[1:])]
    else:
        if not 1<=k<=n:raise ValueError('k outside range')
        den=math.comb(n,k)
        w=[0]*(k-1)+[1]
        for r in range(k,n):w.append(w[-1]*r//(r-k+1))
    assert len(w)==n and sum(w)==den
    return den,w
def ranks(rows,reverse=False):
    n=len(rows);labels=sorted(rows)
    v=[rows[x][0] for x in labels];t=[rows[x][1] for x in labels]
    vsize={r[2] for r in rows.values()};tsize={r[3] for r in rows.values()}
    assert len(vsize)==len(tsize)==1
    key=[int.from_bytes(hashlib.sha256(('tie1|'+s).encode('ascii')).digest(),'big')*(-1 if reverse else 1) for s in labels]
    vr=sorted(range(n),key=lambda i:(v[i],key[i]))
    tr=sorted(range(n),key=lambda i:(t[i],key[i]))
    # Fenwick prefix count of items below i in both orders.
    trank=[0]*n
    for j,i in enumerate(tr):trank[i]=j
    tree=[0]*(n+1);joint=[]
    for i in vr:
        j=trank[i];cnt=0
        while j:
            cnt+=tree[j];j-=j&-j
        joint.append(cnt)
        j=trank[i]+1
        while j<=n:
            tree[j]+=1;j+=j&-j
    return v,t,vr,tr,joint,next(iter(vsize)),next(iter(tsize))
def summarize(order,k,replace=False):
    v,t,vr,tr,joint,nv,nt=order
    n=len(v);den,w=weights(n,k,replace)
    both=sum(w[j] for j in joint)
    pure=sum(weight*t[i] for weight,i in zip(w,vr))
    leak=sum(weight*t[i] for weight,i in zip(w,tr))
    vv=sum(weight*v[i] for weight,i in zip(w,vr))
    vl=sum(weight*v[i] for weight,i in zip(w,tr))
    assert 0<=both<=den and pure<=leak and vv>=vl
    return dict(n=n,k=k,replace=replace,change_pct=(den-both)*100/den,
        avg_test_clean_pp=pure*100/(den*nt),avg_test_leaky_pp=leak*100/(den*nt),
        uplift_pp=(leak-pure)*100/(den*nt),avg_val_decline_pp=(vv-vl)*100/(den*nv))
def oracle(rows,k,replace):
    v,t,a,b,_,nv,nt=ranks(rows)
    i={x:p for p,x in enumerate(a)};j={x:p for p,x in enumerate(b)}
    pairs=itertools.product(range(len(rows)),repeat=k) if replace else itertools.combinations(range(len(rows)),k)
    count,diff,delta=0,0,0
    for group in pairs:
        av=max(group,key=i.get);at=max(group,key=j.get)
        count+=1;diff+=int(av!=at);delta+=t[at]-t[av]
    return diff*100/count,delta*100/(count*nt)
def selftest():
    n=7
    for offset in range(9):
        vals={str(i):(int((i+offset)**2%5),(i*7+offset)%6,10,20) for i in range(n)}
        for k in (1,2,3,4):
            for rep in [False,True]:
                est=summarize(ranks(vals),k,rep)
                a,b=oracle(vals,k,rep)
                assert abs(a-est['change_pct'])<1e-12 and abs(b-est['uplift_pp'])<1e-12
    return 9*4*2
def run(root=ROOT/'evidence'):
    print('brute-force cross checks',selftest())
    audit=json.loads((root/'audit.json').read_bytes())
    assert all(r['metric']=='last_test' for r in audit['rows'])
    for f in ['search.csv','held_out.csv']:assert hashlib.sha256((root/f).read_bytes()).hexdigest()==audit[f]
    results=[]
    for name,data in curves(root).items():
        order=ranks(data);alt=ranks(data,True)
        for replace,counts in [(False,[1,3,6,10,25,50,100,200,500,1000,len(data)]),(True,[1,3,6,10,25,50,100,200])]:
            for k in counts:
                main=summarize(order,k,replace);flip=summarize(alt,k,replace)
                row=dict(dataset=name,**main,rev_change_pct=flip['change_pct'],rev_uplift_pp=flip['uplift_pp'])
                results.append(row)
                if k in (6,100,1000) and not replace:print(name,k,round(row['change_pct'],4),round(row['uplift_pp'],6),round(row['rev_uplift_pp'],6))
    with (root/'selection.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path,default=ROOT/'evidence')
    run(parser.parse_args().evidence)
