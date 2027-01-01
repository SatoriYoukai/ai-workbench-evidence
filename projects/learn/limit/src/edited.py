"""A minimum-cardinality coefficient edit to Weng's two-quadratic policy.
The physical dynamics here are nominal. A stronger upper check allows
small errors in guard evaluation alone. All branch comparisons are exact
integer interval comparisons in the checker.
"""
from bisect import bisect_right
from pathlib import Path
from fractions import Fraction as R
import json,sys
from critical import S,F,word,prop,isolate,coarse,check_trig,DECISIONS
from optimal import CUTS_INT,PLANS
from continuous import OBS,GOAL,init,advance,xb,velocity_min,cover
from envpool_guard import curve,MARGIN

# f(v) = base + v*(m + n*v)
P0=(-474*F,6490*F,-133)
Q0=(-849*F,8220*F,178)
P=(-474*F,8000*F,-250)
Q=(-847*F,8220*F,150)
Q2=(-846*F,8700*F,178)
SPEED=22*F

def choices(z,j,negative=Q):
    l,h=xb(z)
    l-=OBS;h+=OBS
    lo=velocity_min(z);hi=2*z[1]-lo
    if j:
        lo-=OBS;hi+=OBS
    ans=set()
    if lo<0:
        a,b=curve(lo,min(hi,0),*negative,MARGIN)
        if h>a:ans.add(-1)
        if l<=b:ans.add(1)
    if hi>=0:
        if hi>=SPEED or h>=0:ans.add(1)
        if lo<SPEED and l<0:
            a,b=curve(max(lo,0),min(hi,SPEED),*P,MARGIN)
            if h>=a:ans.add(-1)
            if l<b:ans.add(1)
    assert ans
    return sorted(ans)

def settle(l,h,T,negative):
    if h-l>2*F:return
    states=[init(l,h)]
    for i in range(T):
        new=[]
        for z in states:
            for d in choices(z,i,negative):
                y=advance(z,d,0)
                if y is None:return
                if xb(y)[0]<GOAL or velocity_min(y)<0:
                    new.append(y)
        if not new:return i+1
        if len(new)>16:return
        states=new

def agree(l,h,T,a,b,negative):
    i=bisect_right(CUTS_INT,l)
    assert i==bisect_right(CUTS_INT,h) and PLANS[i]==(a,b)
    z=init(l,h)
    for j,f in enumerate(word(T,a,b)):
        assert choices(z,j,negative)==[f//F],(l,h,T,j,choices(z,j,negative))
        z=advance(z,f//F,0)
        assert z is not None

def forced(l,h,T,j,sign):
    a,b,_=DECISIONS[103-T]
    route=word(T,a,b)
    assert route[j]==sign*F
    z=init(l,h)
    for f in route[:j]:
        z=advance(z,f//F,0)
        assert z is not None and xb(z)[1]<GOAL
    x,X=xb(z)
    v=velocity_min(z);V=2*z[1]-v
    if T>100:
        assert X<0 and 0<v<=V<SPEED
        f=P0
    else:
        assert V<0
        f=Q0
    a,b=curve(v,V,*f,0)
    return [T,j,sign,x,X,v,V,x-b,X-a]

def obstruction(roots):
    witnesses=[]
    for t,i,r,j in ((101,12,103,17),(99,37,84,33)):
        a=forced(*roots[t],t,i,1)
        b=forced(*roots[r],r,j,-1)
        print("witness",a,b)
        if t==101:assert 0<a[5]<=a[6]<b[5]
        else:assert b[6]<a[5]<=a[6]<0
        assert a[7]>max(0,b[8])
        witnesses.append((a,b))
    return witnesses

def run(negative=Q):
    check_trig()
    pts=coarse()
    roots={}
    edges=[-600*F]
    for k,(a,b,m) in enumerate(DECISIONS):
        T=103-k
        l,h=isolate(T,word(T,a,b),m,pts[k])
        roots[T]=(l,h)
        z=h+S//10**6
        assert z<pts[k+1]
        agree(l,z,T,a,b,negative)
        edges.append(z)
    edges.append(-400*F)
    witnesses=obstruction(roots)
    proof=[]
    for k,(l,h) in enumerate(zip(edges,edges[1:])):
        T=104-k
        # The previous clock must still make this deadline up to H_{T-1}.
        # Its own shorter deadline covers the remaining thin strip [root,z].
        if T>=84:h=roots[T-1][1]
        rows=cover(l,h,lambda a,b:settle(a,b,T,negative))
        assert max(v for _,_,v in rows)<=T
        print('plateau',T,len(rows),flush=True)
        proof.append([T,rows])
    assert sum(int(x!=y) for x,y in zip(P+negative,P0+Q0))==4
    print('verified full domain',sum(len(r) for t,r in proof),'boxes and',len(roots),'root neighborhoods')
    return dict(coefficients=(P,negative),witnesses=witnesses,edges=edges,proof=proof)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    rows=run(Q2 if '--alt' in sys.argv[2:] else Q)
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(rows,indent=1)+'\n','utf8')
