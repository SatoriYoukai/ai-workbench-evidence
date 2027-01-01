"""Check the practical integer clock with uncertain dynamics.
A perturbed observed reset may choose either adjacent clock at a cut.
"""
from pathlib import Path
from fractions import Fraction as R
import json,sys
from optimal import PLANS,CUTS_INT
from continuous import S,F,GOAL,init,advance,xb,velocity_min,check_trig,cover

def bounds(a,b,idx):
    if b-a>2*F:return
    x=init(a,b)
    k,l=PLANS[idx]
    first=105
    for i in range(104):
        x=advance(x,-1 if k<=i<l else 1)
        if x is None:return
        lo,hi=xb(x)
        if hi>=GOAL:first=min(first,i+1)
        if lo>=GOAL and velocity_min(x)>=0:return first,i+1

def check(a,b,error,width):
    ls,hs=[],[]
    for i,(low,high) in enumerate(zip((-600*F,)+CUTS_INT,CUTS_INT+(-400*F,))):
        l,h=max(a,low-error),min(b,high+error)
        if l>h:continue
        p=bounds(l,h,i)
        if p is None:return
        ls.append(p[0])
        hs.append(p[1])
    assert len(ls)
    if min(ls)<max(hs) and b-a>width:return
    return [min(ls),max(hs)]

def run():
    check_trig()
    # 0.0004 on the initial measurement, plus 1e-10 per state update.
    error=400*S//10**6
    rows=cover(-600*F,-400*F,lambda a,b:check(a,b,error,S//10**6))
    pt=[sum(R((b-a)*t[k],200*F) for a,b,t in rows) for k in range(2)]
    assert all(83<=t[0]<=t[1]<=104 for a,b,t in rows)
    print("leaves",len(rows),"mean",pt,list(map(float,pt)))
    return rows
if __name__=="__main__":
    if not __debug__:raise RuntimeError("assertions required")
    x=run()
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(x,indent=1)+'\n','utf8')
