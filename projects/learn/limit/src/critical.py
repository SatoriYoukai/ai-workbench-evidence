"""Nominal, real arithmetic. Close each gap between the coarse all-control
lower bound and a critical bang-bang trajectory. See the accompanying proof.
"""
from pathlib import Path
from fractions import Fraction as R
from functools import lru_cache
import sys,json
DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(DIR.parents[1]/'cover'/'study'))
from continuous import S,F,Q,GOAL,up,trig,check_trig
trig=lru_cache(maxsize=2048)(trig)
assert S==10**18

DECISIONS=(
 (17,55,589808197485),
 (15,53,505824809309),
 (13,51,482299248132),
 (0,38,473542039254),
 (0,37,472062350066),
 (0,37,470451882860),
 (0,37,468660500832),
 (0,37,466664920680),
 (0,37,464438302116),
 (0,37,461949555360),
 (0,36,459208424990),
 (0,36,456251415127),
 (0,36,452926908384),
 (0,36,449179113151),
 (0,35,444977303152),
 (0,35,440434834285),
 (0,35,435262389417),
 (0,34,429356614941),
 (0,34,422931274648),
 (0,34,415486000786),
 (0,33,407092752584),
)

def word(T,a,b):
    return tuple(-F if a<=i<b else F for i in range(T))

def families(T):
    # 36 ordinary controls after the last exception.
    for I in [()] + [(i,) for i in range(T-36)]+[
            (i,j) for i in range(T-36) for j in range(i+36,T-36)]:
        yield I,tuple(F*(-1)**sum(k>i for k in I) for i in range(T))

def prop(route,I,box,grad=False,safe=False):
    # X_0 and the exceptional accelerations are independent coordinates.
    n=len(box)
    mid=[(l+h)//2 for l,h in box]
    rad=[h-m for m,(l,h) in zip(mid,box)]
    x=mid[0];v=0;r=0
    a=[rad[0]]+[0]*(n-1)
    b=[0]*n
    e=[0]*n
    for i,force in enumerate(route):
        w=r+sum(map(abs,a))
        if w>S or abs(3*x)>7*S:return
        c,s=trig(3*x)
        p=3*s;d=abs(p)+abs(Q//10+10*p)
        assert 5*d<=Q
        j=0
        if i in I:
            j=I.index(i)+1
            force=mid[j]
        if grad:
            for k in range(n):
                err=up((9*w+3*2048)*(abs(a[k])+e[k]),Q)
                e[k]+=up(21*d*e[k],40*Q)+11*(1+err)
        r+=up(21*d*r,40*Q)+11*(up(9*w*w,800*S)+64)
        v+=force-c//400
        x+=v
        for k in range(n):
            b[k]+=p*a[k]//Q
            if j==k and j>0:b[k]+=rad[k]
            a[k]+=b[k]
        if safe:
            ww=r+sum(map(abs,a))
            if x-ww<=-1200*F or x+ww>=600*F or abs(v)+sum(map(abs,b))+up(r,10)>=70*F:return
    w=r+sum(map(abs,a))
    return x-w,x+w,v-sum(map(abs,b))-up(r,10),a,e

def isolate(T,route,guess,low):
    m=-guess*10**6
    lo,hi=m-10000000,m+10000000
    left=prop(route,(),[(lo,lo)],safe=True)
    right=prop(route,(),[(hi,hi)],safe=True)
    assert left[1]<GOAL<right[0] and low<lo<hi,(T,left,right)
    span=prop(route,(),[(low,hi)],grad=True,safe=True)
    assert span and span[2]>0 and span[3][0]>span[4][0],(T,span)
    return lo,hi

def prove(T,route,low,hi):
    counts=dict(families=0,strict=0,dominated=0,maxdepth=0)
    candidates=set()
    for I,fixed in families(T):
        counts['families']+=1
        match=all(u==a or i in I for i,(u,a) in enumerate(zip(route,fixed)))
        todo=[([(low,hi)]+[(-F,F)]*len(I),0)]
        while todo:
            box,depth=todo.pop()
            counts['maxdepth']=max(depth,counts['maxdepth'])
            assert depth<60,(T,I,box)
            p=prop(fixed,I,box)
            if p is not None and p[1]<GOAL:
                counts['strict']+=1
                continue
            if match:
                ext=[box[0]]+[(min(l,route[i]),max(h,route[i])) for i,(l,h) in zip(I,box[1:])]
                p=prop(fixed,I,ext,grad=True)
                if p and all((a if route[i]>0 else -a)>e
                             for i,a,e in zip(I,p[3][1:],p[4][1:])):
                    counts['dominated']+=1
                    candidates.add(I)
                    continue
            k=max(range(len(box)),key=lambda k:(box[k][1]-box[k][0])*(12 if k else 1))
            l,h=box[k];m=(l+h)//2
            assert l<m<h
            for sub in ((m,h),(l,m)):
                todo.append((box[:k]+[sub]+box[k+1:],depth+1))
    assert candidates
    return counts,sorted(candidates)

def coarse():
    pts=[int(k)*1000 for k in (DIR.parent/'records'/'bands.txt').read_text('ascii').splitlines()]
    assert len(pts)==22 and pts[-1]==-400*F and -600*F<pts[0] and all(l<h for l,h in zip(pts,pts[1:]))
    return pts

def check(T):
    k=103-T
    low,nxt=coarse()[k:k+2]
    a,b,guess=DECISIONS[k]
    assert 0<=a<b<T and 0<=k<21
    route=word(T,a,b)
    lo,hi=isolate(T,route,guess,low)
    assert hi<nxt
    counts,dominated=prove(T,route,low,hi)
    print(T,a,b,lo,hi,counts,dominated,flush=True)
    return [T,a,b,lo,hi,counts,dominated]

def main():
    if not __debug__:raise RuntimeError('assertions required')
    check_trig()
    if sys.argv[1:2]==['--one']:
        for t in sys.argv[2:]:check(int(t))
        return
    rows=[check(T) for T in range(103,82,-1)]
    for j in (3,4):
        mean=83+sum(R(row[j]+600*F,200*F) for row in rows)
        print('mean',mean,float(mean))
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(rows,indent=1)+'\n','utf8')
if __name__=='__main__':main()
